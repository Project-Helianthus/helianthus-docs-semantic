package eebus

import (
	"context"
	"errors"
	"time"

	eebusapi "github.com/Project-Helianthus/helianthus-eebus-go/api"
	ucapi "github.com/Project-Helianthus/helianthus-eebus-go/usecases/api"
	"github.com/Project-Helianthus/helianthus-eebus-go/usecases/eg/lpp"
	spineapi "github.com/Project-Helianthus/helianthus-spine-go/api"
	"github.com/Project-Helianthus/helianthus-spine-go/model"
	"github.com/Project-Helianthus/helianthus-spine-go/spine"
)

// GridGuard is the simulated control box of a grid operator. It limits the
// production of an inverter.
type GridGuard struct {
	*Peer
	production *lpp.LPP
}

// ListenGridGuard starts one simulated control box on a loopback port.
func ListenGridGuard() (*GridGuard, error) {
	peer, err := newPeer("grid-guard", model.DeviceTypeTypeEnergyManagementSystem)
	if err != nil {
		return nil, err
	}
	guard := spine.NewEntityLocal(peer.device, model.EntityTypeTypeGridGuard, []model.AddressEntityType{1}, 4*time.Second)
	production := lpp.NewLPP(guard, func(string, spineapi.DeviceRemoteInterface, spineapi.EntityRemoteInterface, eebusapi.EventType) {})
	production.AddFeatures()
	production.AddUseCase()
	peer.device.AddEntity(guard)
	peer.serve()
	return &GridGuard{Peer: peer, production: production}, nil
}

// LimitProduction writes one production limit and returns the SPINE result of
// that write. A production limit is not positive.
func (p *GridGuard) LimitProduction(ctx context.Context, entity spineapi.EntityRemoteInterface, watts float64, active bool) (model.ErrorNumberType, error) {
	results := make(chan model.ResultDataType, 1)
	_, err := p.production.WriteProductionLimit(entity, ucapi.LoadLimit{Value: watts, IsActive: active}, func(result model.ResultDataType) {
		results <- result
	})
	if err != nil {
		return 0, err
	}
	select {
	case result := <-results:
		if result.ErrorNumber == nil {
			return 0, errors.New("host answered the write without a result number")
		}
		return *result.ErrorNumber, nil
	case <-ctx.Done():
		return 0, ctx.Err()
	}
}

// ProductionLimit is the limit the host reports for entity.
func (p *GridGuard) ProductionLimit(entity spineapi.EntityRemoteInterface) (ucapi.LoadLimit, error) {
	return p.production.ProductionLimit(entity)
}
