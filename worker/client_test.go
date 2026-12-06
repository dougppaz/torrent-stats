package main

import (
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/betorbr/torrent-stats-worker/tasks"
)

func TestUploadTorrentSendsTaskID(t *testing.T) {
	var gotTaskID, gotInfoHash, gotName string
	var gotFiles string

	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			t.Errorf("unexpected method: %s", r.Method)
		}
		if err := r.ParseMultipartForm(10 << 20); err != nil {
			t.Errorf("parse multipart form: %v", err)
		}
		gotTaskID = r.FormValue("task_id")
		gotInfoHash = r.FormValue("info_hash")
		gotName = r.FormValue("name")
		gotFiles = r.FormValue("files")
		w.WriteHeader(http.StatusCreated)
	}))
	defer srv.Close()

	client := NewClient(srv.URL, "worker-key", 5*time.Second)
	files := []tasks.TorrentFilePayload{{Path: "data/file.bin", Length: 1234}}

	err := client.UploadTorrent(
		"abcdef1234567890abcdef1234567890abcdef12",
		"Test Torrent",
		1234,
		[]byte("d8:announce0:"),
		files,
		"task-abcdef1234567890abcdef1234567890abcdef12-scrape_torrent-aabbccdd",
	)
	if err != nil {
		t.Fatalf("UploadTorrent returned error: %v", err)
	}

	wantTaskID := "task-abcdef1234567890abcdef1234567890abcdef12-scrape_torrent-aabbccdd"
	if gotTaskID != wantTaskID {
		t.Errorf("task_id = %q, want %q", gotTaskID, wantTaskID)
	}
	if gotInfoHash != "abcdef1234567890abcdef1234567890abcdef12" {
		t.Errorf("info_hash = %q", gotInfoHash)
	}
	if gotName != "Test Torrent" {
		t.Errorf("name = %q", gotName)
	}
	wantFiles := `[{"path":"data/file.bin","length":1234}]`
	if gotFiles != wantFiles {
		t.Errorf("files = %q, want %q", gotFiles, wantFiles)
	}
}

func TestUploadTorrentWithoutTaskIDDoesNotSendField(t *testing.T) {
	var gotTaskID string

	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_ = r.ParseMultipartForm(10 << 20)
		gotTaskID = r.FormValue("task_id")
		w.WriteHeader(http.StatusCreated)
	}))
	defer srv.Close()

	client := NewClient(srv.URL, "worker-key", 5*time.Second)
	if err := client.UploadTorrent("abcdef", "n", 1, []byte("meta"), nil, ""); err != nil {
		t.Fatalf("UploadTorrent returned error: %v", err)
	}

	if gotTaskID != "" {
		t.Errorf("task_id field sent for empty task id: %q", gotTaskID)
	}
}
