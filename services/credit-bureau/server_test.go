package main

import (
	"bytes"
	"encoding/json"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"testing"
)

const testKey = "test-key"

func newTestServer(failureRate float64, roll float64) http.Handler {
	logger := slog.New(slog.NewTextHandler(io.Discard, nil))
	cfg := Config{APIKey: testKey, FailureRate: failureRate}
	return NewServer(cfg, logger, func() float64 { return roll }).Routes()
}

func post(t *testing.T, h http.Handler, key string, body any) *httptest.ResponseRecorder {
	t.Helper()
	b, _ := json.Marshal(body)
	req := httptest.NewRequest(http.MethodPost, "/v1/credit-reports", bytes.NewReader(b))
	if key != "" {
		req.Header.Set("X-Partner-Key", key)
	}
	rr := httptest.NewRecorder()
	h.ServeHTTP(rr, req)
	return rr
}

var validReq = CreditReportRequest{ApplicantID: "user-123", DateOfBirth: "1995-04-12", PostalCode: "M3J 1P3"}

func TestCreditReport(t *testing.T) {
	tests := []struct {
		name   string
		key    string
		body   any
		status int
	}{
		{"valid request", testKey, validReq, http.StatusOK},
		{"missing key", "", validReq, http.StatusUnauthorized},
		{"wrong key", "nope", validReq, http.StatusUnauthorized},
		{"bad postal code", testKey, CreditReportRequest{"user-123", "1995-04-12", "12345"}, http.StatusUnprocessableEntity},
		{"bad date", testKey, CreditReportRequest{"user-123", "12/04/1995", "M3J 1P3"}, http.StatusUnprocessableEntity},
		{"bad applicant id", testKey, CreditReportRequest{"a b", "1995-04-12", "M3J 1P3"}, http.StatusUnprocessableEntity},
		{"unknown field", testKey, map[string]string{"applicant_id": "x", "sin": "123"}, http.StatusBadRequest},
	}
	h := newTestServer(0, 1)
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			rr := post(t, h, tc.key, tc.body)
			if rr.Code != tc.status {
				t.Fatalf("status = %d, want %d (body: %s)", rr.Code, tc.status, rr.Body)
			}
		})
	}
}

func TestScoreIsDeterministicAndInRange(t *testing.T) {
	h := newTestServer(0, 1)
	var first, second CreditReport
	_ = json.Unmarshal(post(t, h, testKey, validReq).Body.Bytes(), &first)
	_ = json.Unmarshal(post(t, h, testKey, validReq).Body.Bytes(), &second)

	if first.Score != second.Score {
		t.Fatalf("score not deterministic: %d vs %d", first.Score, second.Score)
	}
	if first.Score < 300 || first.Score > 900 {
		t.Fatalf("score %d out of range 300-900", first.Score)
	}
}

func TestFailureInjection(t *testing.T) {
	// FailureRate 0.5 and a roll of 0.1 must produce a 503.
	h := newTestServer(0.5, 0.1)
	if rr := post(t, h, testKey, validReq); rr.Code != http.StatusServiceUnavailable {
		t.Fatalf("status = %d, want 503", rr.Code)
	}
}

func TestHealth(t *testing.T) {
	rr := httptest.NewRecorder()
	newTestServer(0, 1).ServeHTTP(rr, httptest.NewRequest(http.MethodGet, "/healthz", nil))
	if rr.Code != http.StatusOK {
		t.Fatalf("status = %d, want 200", rr.Code)
	}
}
