package eebus

import (
	"context"
	"errors"
	"fmt"
	"math"
	"time"

	"github.com/Project-Helianthus/helianthus-eebus-go/features/client"
	spineapi "github.com/Project-Helianthus/helianthus-spine-go/api"
	"github.com/Project-Helianthus/helianthus-spine-go/model"
	"github.com/Project-Helianthus/helianthus-spine-go/spine"
)

// EnergyManager is a simulated energy manager. It monitors the entities of the
// host and sets the limits of a battery.
type EnergyManager struct {
	*Peer
	manager *spine.EntityLocal
}

// ListenEnergyManager starts one simulated energy manager on a loopback port.
func ListenEnergyManager() (*EnergyManager, error) {
	peer, err := newPeer("energy-manager", model.DeviceTypeTypeEnergyManagementSystem)
	if err != nil {
		return nil, err
	}
	manager := spine.NewEntityLocal(peer.device, model.EntityTypeTypeCEM, []model.AddressEntityType{1}, 4*time.Second)
	manager.GetOrAddFeature(model.FeatureTypeTypeMeasurement, model.RoleTypeClient)
	manager.GetOrAddFeature(model.FeatureTypeTypeDeviceConfiguration, model.RoleTypeClient)
	peer.device.AddEntity(manager)
	peer.serve()
	return &EnergyManager{Peer: peer, manager: manager}, nil
}

// Monitor reads the measurements and the settings of an entity of the host and
// subscribes to both. An entity without settings is monitored without them.
func (p *EnergyManager) Monitor(entity spineapi.EntityRemoteInterface) error {
	measurement, err := client.NewMeasurement(p.manager, entity)
	if err != nil {
		return err
	}
	if _, err := measurement.Subscribe(); err != nil {
		return err
	}
	if _, err := measurement.RequestDescriptions(nil, nil); err != nil {
		return err
	}
	if _, err := measurement.RequestData(nil, nil); err != nil {
		return err
	}
	if entity.FeatureOfTypeAndRole(model.FeatureTypeTypeDeviceConfiguration, model.RoleTypeServer) == nil {
		return nil
	}
	settings, err := client.NewDeviceConfiguration(p.manager, entity)
	if err != nil {
		return err
	}
	if _, err := settings.Bind(); err != nil {
		return err
	}
	if _, err := settings.Subscribe(); err != nil {
		return err
	}
	if _, err := settings.RequestKeyValueDescriptions(nil, nil); err != nil {
		return err
	}
	_, err = settings.RequestKeyValues(nil, nil)
	return err
}

// Measurements are the values the host last sent for one scope of an entity.
func (p *EnergyManager) Measurements(entity spineapi.EntityRemoteInterface, scope model.ScopeTypeType) []float64 {
	descriptions := remoteData[model.MeasurementDescriptionListDataType](entity, model.FeatureTypeTypeMeasurement, model.FunctionTypeMeasurementDescriptionListData)
	values := remoteData[model.MeasurementListDataType](entity, model.FeatureTypeTypeMeasurement, model.FunctionTypeMeasurementListData)
	var found []float64
	for _, description := range descriptions.MeasurementDescriptionData {
		if description.MeasurementId == nil || description.ScopeType == nil || *description.ScopeType != scope {
			continue
		}
		for _, row := range values.MeasurementData {
			if row.MeasurementId != nil && *row.MeasurementId == *description.MeasurementId && row.Value != nil {
				found = append(found, row.Value.GetValue())
			}
		}
	}
	return found
}

// LimitBattery writes one power limit of a battery, in whole watts, and returns
// the SPINE result of that write with the reason the host gave.
func (p *EnergyManager) LimitBattery(ctx context.Context, entity spineapi.EntityRemoteInterface, key model.DeviceConfigurationKeyNameType, watts int64) (result model.ErrorNumberType, reason string, err error) {
	id, err := settingOf(entity, key)
	if err != nil {
		return 0, "", err
	}
	settings, err := client.NewDeviceConfiguration(p.manager, entity)
	if err != nil {
		return 0, "", err
	}
	counter, err := settings.WriteKeyValues([]model.DeviceConfigurationKeyValueDataType{{
		KeyId: &id, Value: &model.DeviceConfigurationKeyValueValueType{ScaledNumber: &model.ScaledNumberType{Number: value(model.NumberType(watts)), Scale: value(model.ScaleType(0))}},
	}})
	if err != nil {
		return 0, "", err
	}
	results := make(chan model.ResultDataType, 1)
	if err := settings.AddResponseCallback(*counter, func(message spineapi.ResponseMessage) {
		if result, ok := message.Data.(*model.ResultDataType); ok && result.ErrorNumber != nil {
			results <- *result
		}
	}); err != nil {
		return 0, "", err
	}
	select {
	case answer := <-results:
		if answer.Description != nil {
			reason = string(*answer.Description)
		}
		return *answer.ErrorNumber, reason, nil
	case <-ctx.Done():
		return 0, "", ctx.Err()
	}
}

// BatteryLimit is the value the host last sent for one power limit, in watts.
func (p *EnergyManager) BatteryLimit(entity spineapi.EntityRemoteInterface, key model.DeviceConfigurationKeyNameType) (float64, error) {
	id, err := settingOf(entity, key)
	if err != nil {
		return 0, err
	}
	values := remoteData[model.DeviceConfigurationKeyValueListDataType](entity, model.FeatureTypeTypeDeviceConfiguration, model.FunctionTypeDeviceConfigurationKeyValueListData)
	for _, row := range values.DeviceConfigurationKeyValueData {
		if row.KeyId != nil && *row.KeyId == id && row.Value != nil && row.Value.ScaledNumber != nil {
			return row.Value.ScaledNumber.GetValue(), nil
		}
	}
	return math.NaN(), errors.New("the host sent no value of " + string(key))
}

func settingOf(entity spineapi.EntityRemoteInterface, key model.DeviceConfigurationKeyNameType) (model.DeviceConfigurationKeyIdType, error) {
	descriptions := remoteData[model.DeviceConfigurationKeyValueDescriptionListDataType](entity, model.FeatureTypeTypeDeviceConfiguration, model.FunctionTypeDeviceConfigurationKeyValueDescriptionListData)
	for _, description := range descriptions.DeviceConfigurationKeyValueDescriptionData {
		if description.KeyId != nil && description.KeyName != nil && *description.KeyName == key {
			return *description.KeyId, nil
		}
	}
	return 0, fmt.Errorf("the host does not offer %s", key)
}

// remoteData is the last value of one function that the host sent, or the zero
// value when it sent none.
func remoteData[T any](entity spineapi.EntityRemoteInterface, feature model.FeatureTypeType, function model.FunctionType) T {
	var none T
	remote := entity.FeatureOfTypeAndRole(feature, model.RoleTypeServer)
	if remote == nil {
		return none
	}
	if data, ok := remote.DataCopy(function).(*T); ok && data != nil {
		return *data
	}
	return none
}
