// Package main — Enterprise RAG Platform Gateway Daemon
//
// A lightweight Go sidecar that sits in front of the FastAPI backend and
// provides:
//   - Request rate-limiting (token-bucket per remote IP)
//   - Response caching (in-memory LRU for identical query+collection pairs)
//   - Health polling with automatic circuit-breaker (open/half-open/closed)
//   - Structured JSON access logs
//
// Usage:
//
//	gateway --upstream http://localhost:8000 --port 8080 \
//	        --cache-ttl 60 --rate-limit 20 --cb-threshold 5
package main

import (
	"bytes"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"log"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
)

// ───────────────────────────── config ──────────────────────────────

type config struct {
	upstream       string
	port           int
	cacheTTL       time.Duration
	rateLimit      int           // requests per second per IP
	cbThreshold    int           // consecutive failures before opening circuit
	cbResetSeconds int           // seconds before circuit moves to half-open
	healthInterval time.Duration // how often to poll /health
	logJSON        bool
}

func parseConfig() config {
	upstream := flag.String("upstream", "http://localhost:8000", "Upstream RAG API base URL")
	port := flag.Int("port", 8080, "Gateway listen port")
	cacheTTL := flag.Int("cache-ttl", 60, "Query cache TTL in seconds (0 = disabled)")
	rateLimit := flag.Int("rate-limit", 20, "Max requests per second per IP (0 = unlimited)")
	cbThreshold := flag.Int("cb-threshold", 5, "Consecutive failures to open circuit breaker")
	cbReset := flag.Int("cb-reset", 30, "Seconds before circuit breaker half-opens")
	healthInterval := flag.Int("health-interval", 15, "Health poll interval in seconds")
	logJSON := flag.Bool("log-json", false, "Emit structured JSON logs")
	flag.Parse()

	return config{
		upstream:       strings.TrimRight(*upstream, "/"),
		port:           *port,
		cacheTTL:       time.Duration(*cacheTTL) * time.Second,
		rateLimit:      *rateLimit,
		cbThreshold:    *cbThreshold,
		cbResetSeconds: *cbReset,
		healthInterval: time.Duration(*healthInterval) * time.Second,
		logJSON:        *logJSON,
	}
}

// ───────────────────────── circuit breaker ─────────────────────────

type cbState int

const (
	cbClosed   cbState = iota // normal
	cbOpen                    // reject all requests
	cbHalfOpen                // let one probe through
)

type circuitBreaker struct {
	mu          sync.Mutex
	state       cbState
	failures    int
	lastOpened  time.Time
	threshold   int
	resetAfter  time.Duration
}

func newCircuitBreaker(threshold int, reset time.Duration) *circuitBreaker {
	return &circuitBreaker{threshold: threshold, resetAfter: reset}
}

func (cb *circuitBreaker) allow() bool {
	cb.mu.Lock()
	defer cb.mu.Unlock()
	switch cb.state {
	case cbClosed:
		return true
	case cbOpen:
		if time.Since(cb.lastOpened) >= cb.resetAfter {
			cb.state = cbHalfOpen
			return true
		}
		return false
	case cbHalfOpen:
		return true
	}
	return false
}

func (cb *circuitBreaker) recordSuccess() {
	cb.mu.Lock()
	defer cb.mu.Unlock()
	cb.failures = 0
	cb.state = cbClosed
}

func (cb *circuitBreaker) recordFailure() {
	cb.mu.Lock()
	defer cb.mu.Unlock()
	cb.failures++
	if cb.failures >= cb.threshold {
		cb.state = cbOpen
		cb.lastOpened = time.Now()
	}
}

func (cb *circuitBreaker) status() string {
	cb.mu.Lock()
	defer cb.mu.Unlock()
	switch cb.state {
	case cbClosed:
		return "closed"
	case cbOpen:
		return "open"
	case cbHalfOpen:
		return "half-open"
	}
	return "unknown"
}

// ───────────────────────── rate limiter ────────────────────────────

type tokenBucket struct {
	mu       sync.Mutex
	tokens   float64
	maxBurst float64
	refillPS float64
	lastTime time.Time
}

func newBucket(rps int) *tokenBucket {
	burst := float64(rps) * 2
	return &tokenBucket{tokens: burst, maxBurst: burst, refillPS: float64(rps), lastTime: time.Now()}
}

func (tb *tokenBucket) take() bool {
	tb.mu.Lock()
	defer tb.mu.Unlock()
	now := time.Now()
	elapsed := now.Sub(tb.lastTime).Seconds()
	tb.tokens = min64(tb.tokens+elapsed*tb.refillPS, tb.maxBurst)
	tb.lastTime = now
	if tb.tokens >= 1 {
		tb.tokens--
		return true
	}
	return false
}

func min64(a, b float64) float64 {
	if a < b {
		return a
	}
	return b
}

type rateLimiter struct {
	mu      sync.Mutex
	buckets map[string]*tokenBucket
	rps     int
}

func newRateLimiter(rps int) *rateLimiter {
	return &rateLimiter{buckets: make(map[string]*tokenBucket), rps: rps}
}

func (rl *rateLimiter) allow(ip string) bool {
	if rl.rps == 0 {
		return true
	}
	rl.mu.Lock()
	b, ok := rl.buckets[ip]
	if !ok {
		b = newBucket(rl.rps)
		rl.buckets[ip] = b
	}
	rl.mu.Unlock()
	return b.take()
}

// ───────────────────────── response cache ──────────────────────────

type cacheEntry struct {
	body      []byte
	status    int
	headers   http.Header
	expiresAt time.Time
}

type responseCache struct {
	mu      sync.RWMutex
	entries map[string]*cacheEntry
	ttl     time.Duration
	hits    atomic.Int64
	misses  atomic.Int64
}

func newCache(ttl time.Duration) *responseCache {
	c := &responseCache{entries: make(map[string]*cacheEntry), ttl: ttl}
	go c.evictLoop()
	return c
}

func (c *responseCache) get(key string) (*cacheEntry, bool) {
	c.mu.RLock()
	e, ok := c.entries[key]
	c.mu.RUnlock()
	if ok && time.Now().Before(e.expiresAt) {
		c.hits.Add(1)
		return e, true
	}
	c.misses.Add(1)
	return nil, false
}

func (c *responseCache) set(key string, entry *cacheEntry) {
	if c.ttl == 0 {
		return
	}
	entry.expiresAt = time.Now().Add(c.ttl)
	c.mu.Lock()
	c.entries[key] = entry
	c.mu.Unlock()
}

func (c *responseCache) evictLoop() {
	ticker := time.NewTicker(30 * time.Second)
	for range ticker.C {
		now := time.Now()
		c.mu.Lock()
		for k, e := range c.entries {
			if now.After(e.expiresAt) {
				delete(c.entries, k)
			}
		}
		c.mu.Unlock()
	}
}

// ───────────────────────── gateway server ──────────────────────────

type gateway struct {
	cfg     config
	cb      *circuitBreaker
	rl      *rateLimiter
	cache   *responseCache
	client  *http.Client
	logger  *structLogger
	healthy atomic.Bool
}

func newGateway(cfg config) *gateway {
	g := &gateway{
		cfg:   cfg,
		cb:    newCircuitBreaker(cfg.cbThreshold, time.Duration(cfg.cbResetSeconds)*time.Second),
		rl:    newRateLimiter(cfg.rateLimit),
		cache: newCache(cfg.cacheTTL),
		client: &http.Client{Timeout: 60 * time.Second},
		logger: &structLogger{jsonMode: cfg.logJSON},
	}
	g.healthy.Store(true)
	return g
}

func (g *gateway) start() error {
	go g.healthPoller()

	mux := http.NewServeMux()
	mux.HandleFunc("/", g.proxyHandler)
	mux.HandleFunc("/gateway/status", g.statusHandler)

	addr := fmt.Sprintf(":%d", g.cfg.port)
	g.logger.info("gateway started", map[string]any{
		"upstream": g.cfg.upstream,
		"addr":     addr,
		"cache_ttl": g.cfg.cacheTTL.String(),
	})

	srv := &http.Server{Addr: addr, Handler: mux, ReadTimeout: 30 * time.Second, WriteTimeout: 90 * time.Second}

	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)
	go func() {
		<-quit
		g.logger.info("gateway shutting down", nil)
		os.Exit(0)
	}()

	return srv.ListenAndServe()
}

func (g *gateway) proxyHandler(w http.ResponseWriter, r *http.Request) {
	start := time.Now()

	// Extract real IP
	ip := r.Header.Get("X-Forwarded-For")
	if ip == "" {
		ip = r.RemoteAddr
	}
	if idx := strings.LastIndex(ip, ":"); idx != -1 {
		ip = ip[:idx]
	}

	// Rate limit
	if !g.rl.allow(ip) {
		http.Error(w, `{"detail":"rate limit exceeded"}`, http.StatusTooManyRequests)
		g.logger.warn("rate limited", map[string]any{"ip": ip, "path": r.URL.Path})
		return
	}

	// Circuit breaker
	if !g.cb.allow() {
		http.Error(w, `{"detail":"upstream unavailable (circuit open)"}`, http.StatusServiceUnavailable)
		return
	}

	// Cache only GET and POST /query
	cacheKey := ""
	cacheable := r.Method == http.MethodGet || (r.Method == http.MethodPost && r.URL.Path == "/query")
	if cacheable && g.cfg.cacheTTL > 0 {
		cacheKey = r.Method + "|" + r.URL.RequestURI()
		if r.Method == http.MethodPost {
			body, err := io.ReadAll(r.Body)
			if err == nil {
				r.Body = io.NopCloser(bytes.NewReader(body))
				cacheKey += "|" + string(body)
			}
		}
		if entry, ok := g.cache.get(cacheKey); ok {
			w.Header().Set("X-Cache", "HIT")
			for k, vs := range entry.headers {
				for _, v := range vs {
					w.Header().Set(k, v)
				}
			}
			w.WriteHeader(entry.status)
			w.Write(entry.body) //nolint:errcheck
			return
		}
	}

	// Forward to upstream
	upstreamURL := g.cfg.upstream + r.URL.RequestURI()
	req, err := http.NewRequestWithContext(r.Context(), r.Method, upstreamURL, r.Body)
	if err != nil {
		http.Error(w, `{"detail":"internal gateway error"}`, http.StatusInternalServerError)
		return
	}
	for k, vs := range r.Header {
		for _, v := range vs {
			req.Header.Add(k, v)
		}
	}
	req.Header.Set("X-Forwarded-For", ip)

	resp, err := g.client.Do(req)
	if err != nil {
		g.cb.recordFailure()
		g.logger.error("upstream error", map[string]any{"error": err.Error(), "path": r.URL.Path})
		http.Error(w, `{"detail":"upstream error"}`, http.StatusBadGateway)
		return
	}
	defer resp.Body.Close()
	g.cb.recordSuccess()

	respBody, _ := io.ReadAll(resp.Body)

	// Copy headers
	w.Header().Set("X-Cache", "MISS")
	w.Header().Set("X-Gateway", "enterprise-rag-gateway/1.0")
	for k, vs := range resp.Header {
		for _, v := range vs {
			w.Header().Add(k, v)
		}
	}
	w.WriteHeader(resp.StatusCode)
	w.Write(respBody) //nolint:errcheck

	// Store in cache if appropriate
	if cacheable && cacheKey != "" && resp.StatusCode == http.StatusOK {
		g.cache.set(cacheKey, &cacheEntry{body: respBody, status: resp.StatusCode, headers: resp.Header.Clone()})
	}

	dur := time.Since(start)
	g.logger.info("proxied", map[string]any{
		"method": r.Method, "path": r.URL.Path,
		"status": resp.StatusCode, "duration_ms": dur.Milliseconds(), "ip": ip,
	})
}

func (g *gateway) statusHandler(w http.ResponseWriter, _ *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(map[string]any{ //nolint:errcheck
		"status":          "ok",
		"upstream":        g.cfg.upstream,
		"upstream_healthy": g.healthy.Load(),
		"circuit_breaker": g.cb.status(),
		"cache_hits":      g.cache.hits.Load(),
		"cache_misses":    g.cache.misses.Load(),
		"rate_limit_rps":  g.cfg.rateLimit,
	})
}

func (g *gateway) healthPoller() {
	tick := time.NewTicker(g.cfg.healthInterval)
	for range tick.C {
		resp, err := g.client.Get(g.cfg.upstream + "/health")
		if err != nil || resp.StatusCode >= 500 {
			g.healthy.Store(false)
			g.cb.recordFailure()
		} else {
			g.healthy.Store(true)
			g.cb.recordSuccess()
			resp.Body.Close()
		}
	}
}

// ─────────────────────── structured logger ─────────────────────────

type structLogger struct {
	jsonMode bool
	mu       sync.Mutex
}

func (l *structLogger) log(level string, msg string, fields map[string]any) {
	l.mu.Lock()
	defer l.mu.Unlock()
	if l.jsonMode {
		if fields == nil {
			fields = map[string]any{}
		}
		fields["level"] = level
		fields["msg"] = msg
		fields["ts"] = time.Now().Format(time.RFC3339)
		b, _ := json.Marshal(fields)
		log.Println(string(b))
		return
	}
	parts := []string{fmt.Sprintf("[%s] %s", strings.ToUpper(level), msg)}
	for k, v := range fields {
		parts = append(parts, fmt.Sprintf("%s=%v", k, v))
	}
	log.Println(strings.Join(parts, " "))
}

func (l *structLogger) info(msg string, fields map[string]any)  { l.log("info", msg, fields) }
func (l *structLogger) warn(msg string, fields map[string]any)  { l.log("warn", msg, fields) }
func (l *structLogger) error(msg string, fields map[string]any) { l.log("error", msg, fields) }

// ───────────────────────────── main ────────────────────────────────

func main() {
	cfg := parseConfig()

	// Also accept PORT env override (for container deployments)
	if p := os.Getenv("GATEWAY_PORT"); p != "" {
		if n, err := strconv.Atoi(p); err == nil {
			cfg.port = n
		}
	}

	g := newGateway(cfg)
	if err := g.start(); err != nil {
		fmt.Fprintf(os.Stderr, "gateway error: %v\n", err)
		os.Exit(1)
	}
}
