package can_test

import (
	"crypto/sha256"
	"encoding/hex"
	"maps"
	"path/filepath"
	"testing"
)

type gatewayRun struct {
	BinarySHA256   string             `json:"binary_sha256"`
	TestName       string             `json:"live_test_name"`
	ExitCode       *int               `json:"live_test_exit_code"`
	ElapsedSeconds float64            `json:"live_test_elapsed_seconds"`
	CaseSeconds    map[string]float64 `json:"passed_case_elapsed_seconds"`
}

func TestGatewayCANReceiptExecutionEvidence(t *testing.T) {
	const receiptPath = "../../receipts/can.json"
	var receipt struct {
		Gateway struct {
			gatewayRun
			Artifact string   `json:"execution_artifact"`
			Cases    []string `json:"instances"`
		} `json:"gateway"`
	}
	decode(t, readFile(t, receiptPath), &receipt)
	gateway := receipt.Gateway
	digest, err := hex.DecodeString(gateway.BinarySHA256)
	if err != nil || len(digest) != sha256.Size || gateway.Artifact == "" {
		t.Fatal("gateway receipt must identify the executable by SHA-256 and link its execution record")
	}
	var run gatewayRun
	decode(t, readFile(t, filepath.Join(filepath.Dir(receiptPath), gateway.Artifact)), &run)
	if run.BinarySHA256 != gateway.BinarySHA256 || run.TestName != gateway.TestName || run.TestName != "TestGatewayCANVcan" {
		t.Fatal("gateway execution record must identify the same executable and test as the receipt")
	}
	if run.ExitCode == nil || gateway.ExitCode == nil || *run.ExitCode != 0 || *gateway.ExitCode != 0 ||
		run.ElapsedSeconds <= 0 || run.ElapsedSeconds != gateway.ElapsedSeconds || !maps.Equal(run.CaseSeconds, gateway.CaseSeconds) {
		t.Fatal("gateway execution record must substantiate the passing result and timings in the receipt")
	}
	instances, _ := configuredCANMatrix(t)
	if len(run.CaseSeconds) != len(instances) || len(gateway.Cases) != len(instances) {
		t.Fatal("gateway execution record must cover the complete configured matrix")
	}
	for i, instance := range instances {
		if gateway.Cases[i] != instance.Name || run.CaseSeconds[instance.Name] <= 0 {
			t.Fatalf("gateway execution record lacks a passing result for %s", instance.Name)
		}
	}
}
