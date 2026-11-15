package main

import (
	"crypto/sha256"
	"crypto/subtle"
	"encoding/binary"
	"encoding/json"
	"log/slog"
	"math/rand"
	"net/http"
	"regexp"
	"time"
)

// Config controls auth and the failure-injection knobs.
type Config struct {
	APIKey      string
	FailureRate float64       // 0.0–1.0 chance of returning a 503
	Latency     time.Duration // artificial delay per request
}

// Server holds dependencies for the HTTP handlers.
type Server struct {
	cfg    Config
	log    *slog.Logger
	random func() float64
}

// NewServer builds a Server. random may be nil (uses math/rand); tests inject
// a deterministic function to exercise the failure path.
func NewServer(cfg Config, log *slog.Logger, random func() float64) *Server {
	if random == nil {
		random = rand.Float64
	}
	return &Server{cfg: cfg, log: log, random: random}
}

// CreditReportRequest is the partner's inbound contract.
type CreditReportRequest struct {
	ApplicantID string `json:"applicant_id"`
	DateOfBirth string `json:"date_of_birth"` // YYYY-MM-DD
	PostalCode  string `json:"postal_code"`   // Canadian, e.g. M3J 1P3
}

// CreditReport is the partner's response contract.
type CreditReport struct {
	ReportID       string    `json:"report_id"`
	ApplicantID    string    `json:"applicant_id"`
	Score          int       `json:"score"`           // 300–900 (Canadian range)
	OpenTradelines int       `json:"open_tradelines"` // number of open credit accounts
	Delinquencies  int       `json:"delinquencies_24m"`
	GeneratedAt    time.Time `json:"generated_at"`
}

type apiError struct {
	Code    string `json:"code"`
	Message string `json:"message"`
}

var (
	postalRe = regexp.MustCompile(`^[A-Za-z]\d[A-Za-z][ -]?\d[A-Za-z]\d$`)
	idRe     = regexp.MustCompile(`^[A-Za-z0-9_-]{3,64}$`)
)

// Routes wires the endpoints with middleware.
func (s *Server) Routes() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", s.health)
	mux.Handle("POST /v1/credit-reports", s.requireAPIKey(http.HandlerFunc(s.creditReport)))
	return s.logRequests(mux)
}

func (s *Server) health(w http.ResponseWriter, _ *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
}

func (s *Server) creditReport(w http.ResponseWriter, r *http.Request) {
	if s.cfg.Latency > 0 {
		select {
		case <-time.After(s.cfg.Latency):
		case <-r.Context().Done():
			return // caller gave up (timeout); don't do extra work
		}
	}
	if s.random() < s.cfg.FailureRate {
		writeJSON(w, http.StatusServiceUnavailable,
			apiError{"BUREAU_UNAVAILABLE", "upstream bureau temporarily unavailable"})
		return
	}

	r.Body = http.MaxBytesReader(w, r.Body, 1<<16)
	var req CreditReportRequest
	dec := json.NewDecoder(r.Body)
	dec.DisallowUnknownFields()
	if err := dec.Decode(&req); err != nil {
		writeJSON(w, http.StatusBadRequest, apiError{"INVALID_JSON", "request body is not valid JSON"})
		return
	}
	if msg := validate(req); msg != "" {
		writeJSON(w, http.StatusUnprocessableEntity, apiError{"VALIDATION_ERROR", msg})
		return
	}

	writeJSON(w, http.StatusOK, buildReport(req))
}

func validate(req CreditReportRequest) string {
	if !idRe.MatchString(req.ApplicantID) {
		return "applicant_id must be 3-64 chars: letters, digits, _ or -"
	}
	if _, err := time.Parse("2006-01-02", req.DateOfBirth); err != nil {
		return "date_of_birth must be YYYY-MM-DD"
	}
	if !postalRe.MatchString(req.PostalCode) {
		return "postal_code must be a Canadian postal code"
	}
	return ""
}

// buildReport derives a deterministic report from the applicant's identity so
// the same person always gets the same score (makes tests and demos repeatable).
func buildReport(req CreditReportRequest) CreditReport {
	sum := sha256.Sum256([]byte(req.ApplicantID + "|" + req.DateOfBirth))
	n := binary.BigEndian.Uint64(sum[:8])
	return CreditReport{
		ReportID:       "CR-" + hexPrefix(sum[8:14]),
		ApplicantID:    req.ApplicantID,
		Score:          300 + int(n%601), // 300..900
		OpenTradelines: int(sum[14] % 12),
		Delinquencies:  int(sum[15] % 4),
		GeneratedAt:    time.Now().UTC(),
	}
}

func hexPrefix(b []byte) string {
	const hexdigits = "0123456789ABCDEF"
	out := make([]byte, 0, len(b)*2)
	for _, c := range b {
		out = append(out, hexdigits[c>>4], hexdigits[c&0x0f])
	}
	return string(out)
}

// requireAPIKey checks X-Partner-Key using a constant-time comparison to
// avoid leaking key information through response timing.
func (s *Server) requireAPIKey(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		got := r.Header.Get("X-Partner-Key")
		if subtle.ConstantTimeCompare([]byte(got), []byte(s.cfg.APIKey)) != 1 {
			writeJSON(w, http.StatusUnauthorized, apiError{"UNAUTHORIZED", "missing or invalid partner key"})
			return
		}
		next.ServeHTTP(w, r)
	})
}

type statusRecorder struct {
	http.ResponseWriter
	status int
}

func (r *statusRecorder) WriteHeader(code int) {
	r.status = code
	r.ResponseWriter.WriteHeader(code)
}

// logRequests emits one structured log line per request, carrying the
// caller's correlation ID so logs can be joined across services.
func (s *Server) logRequests(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		start := time.Now()
		rec := &statusRecorder{ResponseWriter: w, status: http.StatusOK}
		if cid := r.Header.Get("X-Correlation-ID"); cid != "" {
			w.Header().Set("X-Correlation-ID", cid)
		}
		next.ServeHTTP(rec, r)
		s.log.Info("request",
			"method", r.Method, "path", r.URL.Path, "status", rec.status,
			"duration_ms", time.Since(start).Milliseconds(),
			"correlation_id", r.Header.Get("X-Correlation-ID"))
	})
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}
