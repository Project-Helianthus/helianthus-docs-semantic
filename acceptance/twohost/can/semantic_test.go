package can_test

import (
	"context"
	"math/big"
	"strconv"
	"testing"

	"github.com/Project-Helianthus/helianthus-semreg/semreg/host"
	semreg "github.com/Project-Helianthus/helianthus-semreg/semreg/v1"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/v1/driver"
)

func assertQuantity(t *testing.T, ctx context.Context, site *host.Site, subject, fact, unit, want string) {
	t.Helper()
	cut, err := site.Tree().SemanticInput(driver.Filter{}).Capture(ctx, driver.Filter{})
	if err != nil {
		t.Fatal(err)
	}
	expected, ok := new(big.Rat).SetString(want)
	if !ok {
		t.Fatalf("invalid expected quantity %q", want)
	}
	found := 0
	var seenSubjects []string
	for _, snapshot := range cut.Snapshots {
		for _, envelope := range snapshot.Facts {
			for _, candidate := range envelope.Candidates {
				dims := candidate.Key.Dimensions
				if string(candidate.Key.FactID) != fact || len(dims) != 1 || dims[0].Value.Text == nil {
					continue
				}
				seenSubjects = append(seenSubjects, *dims[0].Value.Text)
				if *dims[0].Value.Text != subject {
					continue
				}
				found++
				if candidate.Value == nil || candidate.Value.Quantity == nil {
					t.Fatalf("%s has no quantity", fact)
				}
				q := candidate.Value.Quantity
				got, ok := new(big.Rat).SetString(string(q.Number.Coefficient) + "e" + strconv.Itoa(int(q.Number.Exponent10)))
				if !ok || got.Cmp(expected) != 0 || string(q.Unit) != unit || candidate.Quality.Availability != semreg.AvailabilityAvailable {
					t.Errorf("%s: got %+v / %s, want %s %s available", fact, q, candidate.Quality.Availability, want, unit)
				}
			}
		}
	}
	if found != 1 {
		t.Fatalf("%s/%s: found %d candidates, subjects for this fact: %v", subject, fact, found, seenSubjects)
	}
}
