// Command credit-bureau is a mock third-party credit bureau API.
//
// It stands in for an external partner (think Equifax / TransUnion) so the
// application-service can be built and tested against a realistic integration:
// API-key authentication, request validation, latency, and intermittent
// failures that the caller must handle gracefully.
package main

import (
	"context"
	"errors"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"
)

func main() {
	logger := slog.New(slog.NewJSONHandler(os.Stdout, nil))

	cfg := Config{
		APIKey:      getenv("PARTNER_API_KEY", "dev-partner-key"),
		FailureRate: getenvFloat("FAILURE_RATE", 0.0),
		Latency:     time.Duration(getenvInt("LATENCY_MS", 0)) * time.Millisecond,
	}
	addr := ":" + getenv("PORT", "8081")

	srv := &http.Server{
		Addr:              addr,
		Handler:           NewServer(cfg, logger, nil).Routes(),
		ReadHeaderTimeout: 5 * time.Second,
	}

	go func() {
		logger.Info("credit-bureau listening", "addr", addr,
			"failure_rate", cfg.FailureRate, "latency_ms", cfg.Latency.Milliseconds())
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			logger.Error("server error", "err", err)
			os.Exit(1)
		}
	}()

	// Graceful shutdown so in-flight requests finish during deploys.
	stop := make(chan os.Signal, 1)
	signal.Notify(stop, syscall.SIGINT, syscall.SIGTERM)
	<-stop
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	_ = srv.Shutdown(ctx)
	logger.Info("credit-bureau stopped")
}

func getenv(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

func getenvInt(k string, def int) int {
	if v, err := strconv.Atoi(os.Getenv(k)); err == nil {
		return v
	}
	return def
}

func getenvFloat(k string, def float64) float64 {
	if v, err := strconv.ParseFloat(os.Getenv(k), 64); err == nil {
		return v
	}
	return def
}
