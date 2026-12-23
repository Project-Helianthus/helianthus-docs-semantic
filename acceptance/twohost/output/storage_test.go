package output_test

import (
	"context"
	"testing"

	"github.com/Project-Helianthus/helianthus-semreg/semreg/v1/operation"
)

type storageVector struct {
	Selectors struct {
		Rate uint16 `json:"rate_word_offset"`
		Mode uint16 `json:"mode_word_offset"`
	}
	Fields struct {
		Rate     uint16 `json:"native.rate_word"`
		Writes   int    `json:"native.write_count"`
		Readback string `json:"native.readback"`
	}
	Context struct {
		Rating    int `json:"rating_W"`
		Requested int `json:"requested_W"`
		Scale     int `json:"scale_factor"`
	}
}

func readStorageVector(t *testing.T, name string) storageVector {
	t.Helper()
	var vector storageVector
	decodeFile(t, "../../vectors/specification/storage/bb04-sunspec-124-"+name+".specification.json", &vector)
	return vector
}

func TestStorageLimits(t *testing.T) {
	for _, limit := range []struct {
		name, operation, argument string
		// mode is the direction bit of StorCtl_Mod, the control mode point.
		mode uint16
	}{
		{"charge", "set_charge_limit", "charge_power", 1},
		{"discharge", "set_discharge_limit", "discharge_power", 2},
	} {
		t.Run(limit.name, func(t *testing.T) {
			ctx, cancel := context.WithTimeout(context.Background(), testLimit)
			defer cancel()
			vector := readStorageVector(t, limit.name+"-qualified")
			if vector.Context.Rating != ratedWatts || vector.Context.Scale != rateScale || vector.Fields.Writes != 2 || vector.Fields.Readback != "match" {
				t.Fatalf("the simulated device does not match the reference: %+v", vector)
			}
			device := startSunSpec(t)
			site := openHost(t, ctx, t.TempDir(), device.instance(t))
			// 4000 W is exactly half the rating. The reference request lies between
			// two steps. The driver sends the lower one and confirms that.
			for _, request := range []struct {
				watts int
				rate  uint16
			}{
				{ratedWatts / 2, 500},
				{vector.Context.Requested, vector.Fields.Rate},
			} {
				device.forget()
				result := setLimit(t, ctx, site, storagePack, limit.operation, limit.argument, quantity(t, request.watts, "unit.watt"))
				if result.Delivery != operation.DeliverySent || result.Acknowledgement != operation.AckAccepted || result.ReadbackRelation != operation.ReadbackConfirms {
					t.Fatalf("limit of %d W ended with %+v", request.watts, result)
				}
				device.expect(t,
					registerRange{sunSpecBase + sunSpecStorage + vector.Selectors.Rate, []uint16{request.rate}},
					registerRange{sunSpecBase + sunSpecStorage + vector.Selectors.Mode, []uint16{limit.mode}})
			}
		})
	}
}

func TestRefusedStorageLimitSendsNothing(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	device := startSunSpec(t)
	site := openHost(t, ctx, t.TempDir(), device.instance(t))
	device.forget()
	for _, limit := range []struct{ vector, operation, argument string }{
		{"charge-bounds-exceeded", "set_charge_limit", "charge_power"},
		{"charge-negative", "set_charge_limit", "charge_power"},
		{"discharge-bounds-exceeded", "set_discharge_limit", "discharge_power"},
		{"discharge-negative", "set_discharge_limit", "discharge_power"},
	} {
		vector := readStorageVector(t, limit.vector)
		result := setLimit(t, ctx, site, storagePack, limit.operation, limit.argument, quantity(t, vector.Context.Requested, "unit.watt"))
		if result.KernelOutcome != operation.OutcomeRejected || result.Delivery != operation.DeliveryNotSent {
			t.Errorf("%s was not refused: %+v", limit.vector, result)
		}
	}
	device.expect(t)
}
