package main

import (
	"flag"
	"fmt"
	"strconv"
	"time"
)

type Config struct {
	APIURL        string
	WorkerKey     string
	ClaimInterval time.Duration
	ScrapeTimeout time.Duration
	HTTPTimeout   time.Duration
	ListenPort    int
}

// DefaultListenPort mirrors the anacrolix/torrent default listen port (42069),
// so an unconfigured worker keeps behaving exactly as before.
const DefaultListenPort = 42069

func ParseConfig(arguments []string, envLookup func(string) (string, bool)) (*Config, error) {
	fs := flag.NewFlagSet("worker", flag.ContinueOnError)

	var apiURLFlag string
	var workerKeyFlag string
	var claimIntervalFlag string
	var scrapeTimeoutFlag string
	var httpTimeoutFlag string
	var listenPortFlag string

	fs.StringVar(&apiURLFlag, "api-url", "", "API URL")
	fs.StringVar(&apiURLFlag, "u", "", "API URL (shorthand)")
	fs.StringVar(&workerKeyFlag, "worker-key", "", "Worker authentication key")
	fs.StringVar(&workerKeyFlag, "k", "", "Worker authentication key (shorthand)")
	fs.StringVar(&claimIntervalFlag, "claim-interval", "", "Claim polling interval (e.g. 30s)")
	fs.StringVar(&claimIntervalFlag, "i", "", "Claim polling interval (shorthand)")
	fs.StringVar(&scrapeTimeoutFlag, "scrape-timeout", "", "Metadata scrape timeout (e.g. 4m)")
	fs.StringVar(&httpTimeoutFlag, "http-timeout", "", "HTTP client timeout (e.g. 120s)")
	fs.StringVar(&listenPortFlag, "listen-port", "", "BitTorrent client listen port")
	fs.StringVar(&listenPortFlag, "p", "", "BitTorrent client listen port (shorthand)")

	if err := fs.Parse(arguments); err != nil {
		return nil, err
	}

	// Resolution with precedence: flag > env
	apiURL := apiURLFlag
	if apiURL == "" {
		if val, ok := envLookup("TORRENT_STATS_API_URL"); ok {
			apiURL = val
		} else if val, ok := envLookup("API_URL"); ok {
			apiURL = val
		} else if val, ok := envLookup("TORRENT_API_URL"); ok {
			apiURL = val
		}
	}

	workerKey := workerKeyFlag
	if workerKey == "" {
		if val, ok := envLookup("TORRENT_STATS_WORKER_KEY"); ok {
			workerKey = val
		} else if val, ok := envLookup("WORKER_KEY"); ok {
			workerKey = val
		} else if val, ok := envLookup("TORRENT_WORKER_KEY"); ok {
			workerKey = val
		}
	}

	claimIntervalStr := claimIntervalFlag
	if claimIntervalStr == "" {
		if val, ok := envLookup("TORRENT_STATS_CLAIM_INTERVAL"); ok {
			claimIntervalStr = val
		} else if val, ok := envLookup("CLAIM_INTERVAL"); ok {
			claimIntervalStr = val
		} else if val, ok := envLookup("TORRENT_CLAIM_INTERVAL"); ok {
			claimIntervalStr = val
		}
	}

	scrapeTimeoutStr := scrapeTimeoutFlag
	if scrapeTimeoutStr == "" {
		if val, ok := envLookup("TORRENT_STATS_SCRAPE_TIMEOUT"); ok {
			scrapeTimeoutStr = val
		} else if val, ok := envLookup("SCRAPE_TIMEOUT"); ok {
			scrapeTimeoutStr = val
		} else if val, ok := envLookup("TORRENT_SCRAPE_TIMEOUT"); ok {
			scrapeTimeoutStr = val
		}
	}

	httpTimeoutStr := httpTimeoutFlag
	if httpTimeoutStr == "" {
		if val, ok := envLookup("TORRENT_STATS_HTTP_TIMEOUT"); ok {
			httpTimeoutStr = val
		} else if val, ok := envLookup("HTTP_TIMEOUT"); ok {
			httpTimeoutStr = val
		} else if val, ok := envLookup("TORRENT_HTTP_TIMEOUT"); ok {
			httpTimeoutStr = val
		}
	}

	listenPortStr := listenPortFlag
	if listenPortStr == "" {
		if val, ok := envLookup("TORRENT_STATS_LISTEN_PORT"); ok {
			listenPortStr = val
		} else if val, ok := envLookup("LISTEN_PORT"); ok {
			listenPortStr = val
		} else if val, ok := envLookup("TORRENT_LISTEN_PORT"); ok {
			listenPortStr = val
		}
	}

	if apiURL == "" {
		return nil, fmt.Errorf("missing required parameter: API URL (--api-url, TORRENT_STATS_API_URL or API_URL)")
	}
	if workerKey == "" {
		return nil, fmt.Errorf("missing required parameter: Worker Key (--worker-key, TORRENT_STATS_WORKER_KEY or WORKER_KEY)")
	}

	claimInterval := 30 * time.Second
	if claimIntervalStr != "" {
		d, err := time.ParseDuration(claimIntervalStr)
		if err != nil {
			return nil, fmt.Errorf("invalid claim interval format %q: %w", claimIntervalStr, err)
		}
		claimInterval = d
	}

	scrapeTimeout := 4 * time.Minute
	if scrapeTimeoutStr != "" {
		d, err := time.ParseDuration(scrapeTimeoutStr)
		if err != nil {
			return nil, fmt.Errorf("invalid scrape timeout format %q: %w", scrapeTimeoutStr, err)
		}
		scrapeTimeout = d
	}

	httpTimeout := 120 * time.Second
	if httpTimeoutStr != "" {
		d, err := time.ParseDuration(httpTimeoutStr)
		if err != nil {
			return nil, fmt.Errorf("invalid http timeout format %q: %w", httpTimeoutStr, err)
		}
		httpTimeout = d
	}

	listenPort := DefaultListenPort
	if listenPortStr != "" {
		port, err := strconv.Atoi(listenPortStr)
		if err != nil {
			return nil, fmt.Errorf("invalid listen port format %q: %w", listenPortStr, err)
		}
		if port < 1 || port > 65535 {
			return nil, fmt.Errorf("invalid listen port %d: must be between 1 and 65535", port)
		}
		listenPort = port
	}

	return &Config{
		APIURL:        apiURL,
		WorkerKey:     workerKey,
		ClaimInterval: claimInterval,
		ScrapeTimeout: scrapeTimeout,
		HTTPTimeout:   httpTimeout,
		ListenPort:    listenPort,
	}, nil
}
