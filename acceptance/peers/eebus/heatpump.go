package eebus

import (
	"time"

	"github.com/Project-Helianthus/helianthus-spine-go/model"
	"github.com/Project-Helianthus/helianthus-spine-go/spine"
)

// The values a heat pump starts with, in tenths of a degree Celsius. They, the
// row numbers below and the operating modes are those of the heating peer in the
// published test material of helianthus-eebusreg.
const (
	HotWaterTenths         = 485
	HotWaterSetpointTenths = 500
	OutdoorTenths          = 75
	RoomTenths             = 201
	RoomSetpointTenths     = 211
)

const (
	measurementRow = model.MeasurementIdType(2)
	functionRow    = model.HvacSystemFunctionIdType(3)
	setpointRow    = model.SetpointIdType(4)
	modeRow        = model.HvacOperationModeIdType(1)
	modeOffRow     = model.HvacOperationModeIdType(2)
)

// HeatPump is a simulated heat pump. It has the hot water circuit, the outdoor
// sensor and the heating zones that were added to it.
type HeatPump struct {
	*Peer
	last  model.AddressEntityType
	zones []heatingZone
}

// heatingZone is one heating zone with its room.
type heatingZone struct{ zone, room *spine.EntityLocal }

// ListenHeatPump starts one simulated heat pump on a loopback port.
func ListenHeatPump() (*HeatPump, error) {
	peer, err := newPeer("heat-pump", model.DeviceTypeTypeHeatgenerationSystem)
	if err != nil {
		return nil, err
	}
	peer.serve()
	return &HeatPump{Peer: peer}, nil
}

// entity returns a new entity. Its address is never used again.
func (p *HeatPump) entity(kind model.EntityTypeType) *spine.EntityLocal {
	p.last++
	return spine.NewEntityLocal(p.device, kind, []model.AddressEntityType{p.last}, 4*time.Second)
}

// AddHotWater adds the hot water circuit.
func (p *HeatPump) AddHotWater() {
	circuit := p.entity(model.EntityTypeTypeDHWCircuit)
	serveTemperature(circuit, model.CommodityTypeTypeDomestichotwater, model.ScopeTypeTypeDhwTemperature, HotWaterTenths)
	serveSetpoint(circuit, model.ScopeTypeTypeDhwTemperature, HotWaterSetpointTenths)
	serveMode(circuit, model.HvacSystemFunctionTypeTypeDhw, model.HvacOperationModeTypeTypeOn, true)
	p.device.AddEntity(circuit)
}

// AddOutdoor adds the outdoor sensor.
func (p *HeatPump) AddOutdoor() {
	outdoor := p.entity(model.EntityTypeTypeTemperatureSensor)
	serveTemperature(outdoor, model.CommodityTypeTypeAir, model.ScopeTypeTypeOutsideAirTemperature, OutdoorTenths)
	p.device.AddEntity(outdoor)
}

// AddZone adds one heating zone with one room.
func (p *HeatPump) AddZone() {
	added := heatingZone{zone: p.entity(model.EntityTypeTypeHeatingZone), room: p.entity(model.EntityTypeTypeHvacRoom)}
	label := model.LabelType("synthetic label")
	serve(added.zone, model.FeatureTypeTypeDeviceClassification, model.FunctionTypeDeviceClassificationUserData,
		&model.DeviceClassificationUserDataType{UserLabel: &label})
	serveTemperature(added.room, model.CommodityTypeTypeAir, model.ScopeTypeTypeRoomAirTemperature, RoomTenths)
	serveSetpoint(added.room, model.ScopeTypeTypeRoomAirTemperature, RoomSetpointTenths)
	serveMode(added.room, model.HvacSystemFunctionTypeTypeHeating, model.HvacOperationModeTypeTypeAuto, false)
	p.device.AddEntity(added.zone)
	p.device.AddEntity(added.room)
	p.zones = append(p.zones, added)
}

// NotifyRoom sends the setpoint, the mode and the temperature of the room of one
// zone to the host again.
func (p *HeatPump) NotifyRoom(zone int) {
	for _, item := range []struct {
		feature  model.FeatureTypeType
		function model.FunctionType
	}{
		{model.FeatureTypeTypeSetpoint, model.FunctionTypeSetpointListData},
		{model.FeatureTypeTypeHvac, model.FunctionTypeHvacSystemFunctionListData},
		{model.FeatureTypeTypeMeasurement, model.FunctionTypeMeasurementListData},
	} {
		feature := p.zones[zone].room.GetOrAddFeature(item.feature, model.RoleTypeServer)
		feature.SetData(item.function, feature.DataCopy(item.function))
	}
}

// SetRoom changes the measured temperature of the room of the oldest zone and
// tells the host.
func (p *HeatPump) SetRoom(tenths int64) {
	setData(p.zones[0].room, model.FeatureTypeTypeMeasurement, model.FunctionTypeMeasurementListData, temperature(tenths))
}

// RemoveZone takes the oldest zone and its room out of the heat pump and tells
// the host.
func (p *HeatPump) RemoveZone() {
	oldest := p.zones[0]
	p.zones = p.zones[1:]
	p.device.RemoveEntity(oldest.room)
	p.device.RemoveEntity(oldest.zone)
}

func serve(entity *spine.EntityLocal, feature model.FeatureTypeType, function model.FunctionType, data any) {
	entity.GetOrAddFeature(feature, model.RoleTypeServer).AddFunctionType(function, true, false)
	setData(entity, feature, function, data)
}

func setData(entity *spine.EntityLocal, feature model.FeatureTypeType, function model.FunctionType, data any) {
	entity.GetOrAddFeature(feature, model.RoleTypeServer).SetData(function, data)
}

func value[T any](v T) *T { return &v }

func tenthsOf(tenths int64) *model.ScaledNumberType {
	return &model.ScaledNumberType{Number: value(model.NumberType(tenths)), Scale: value(model.ScaleType(-1))}
}

func temperature(tenths int64) *model.MeasurementListDataType {
	return &model.MeasurementListDataType{MeasurementData: []model.MeasurementDataType{{MeasurementId: value(measurementRow), Value: tenthsOf(tenths)}}}
}

func serveTemperature(entity *spine.EntityLocal, commodity model.CommodityTypeType, scope model.ScopeTypeType, tenths int64) {
	const feature = model.FeatureTypeTypeMeasurement
	serve(entity, feature, model.FunctionTypeMeasurementDescriptionListData, &model.MeasurementDescriptionListDataType{
		MeasurementDescriptionData: []model.MeasurementDescriptionDataType{{
			MeasurementId: value(measurementRow), CommodityType: value(commodity), ScopeType: value(scope),
			MeasurementType: value(model.MeasurementTypeTypeTemperature), Unit: value(model.UnitOfMeasurementTypedegC),
		}},
	})
	serve(entity, feature, model.FunctionTypeMeasurementListData, temperature(tenths))
}

func serveSetpoint(entity *spine.EntityLocal, scope model.ScopeTypeType, tenths int64) {
	const feature = model.FeatureTypeTypeSetpoint
	serve(entity, feature, model.FunctionTypeSetpointDescriptionListData, &model.SetpointDescriptionListDataType{
		SetpointDescriptionData: []model.SetpointDescriptionDataType{{
			SetpointId: value(setpointRow), ScopeType: value(scope), Unit: value(model.UnitOfMeasurementTypedegC),
			SetpointType: value(model.SetpointTypeTypeValueAbsolute),
		}},
	})
	serve(entity, feature, model.FunctionTypeSetpointListData, &model.SetpointListDataType{
		SetpointData: []model.SetpointDataType{{SetpointId: value(setpointRow), Value: tenthsOf(tenths)}},
	})
}

// serveMode serves a system function in one operation mode that a peer cannot
// change. Hot water has a one-time charge too, which is running.
func serveMode(entity *spine.EntityLocal, kind model.HvacSystemFunctionTypeType, mode model.HvacOperationModeTypeType, charge bool) {
	const feature = model.FeatureTypeTypeHvac
	serve(entity, feature, model.FunctionTypeHvacSystemFunctionDescriptionListData, &model.HvacSystemFunctionDescriptionListDataType{
		HvacSystemFunctionDescriptionData: []model.HvacSystemFunctionDescriptionDataType{{
			SystemFunctionId: value(functionRow), SystemFunctionType: value(kind),
		}},
	})
	serve(entity, feature, model.FunctionTypeHvacOperationModeDescriptionListData, &model.HvacOperationModeDescriptionListDataType{
		HvacOperationModeDescriptionData: []model.HvacOperationModeDescriptionDataType{
			{OperationModeId: value(modeRow), OperationModeType: value(mode)},
			{OperationModeId: value(modeOffRow), OperationModeType: value(model.HvacOperationModeTypeTypeOff)},
		},
	})
	serve(entity, feature, model.FunctionTypeHvacSystemFunctionOperationModeRelationListData, &model.HvacSystemFunctionOperationModeRelationListDataType{
		HvacSystemFunctionOperationModeRelationData: []model.HvacSystemFunctionOperationModeRelationDataType{{
			SystemFunctionId: value(functionRow), OperationModeId: []model.HvacOperationModeIdType{modeRow, modeOffRow},
		}},
	})
	state := model.HvacSystemFunctionDataType{
		SystemFunctionId: value(functionRow), CurrentOperationModeId: value(modeRow), IsOperationModeIdChangeable: value(false),
	}
	if charge {
		state.IsOverrunActive = value(true)
		serve(entity, feature, model.FunctionTypeHvacOverrunDescriptionListData, &model.HvacOverrunDescriptionListDataType{
			HvacOverrunDescriptionData: []model.HvacOverrunDescriptionDataType{{
				OverrunId: value(model.HvacOverrunIdType(0)), OverrunType: value(model.HvacOverrunTypeTypeOneTimeDhw),
				AffectedSystemFunctionId: []model.HvacSystemFunctionIdType{functionRow},
			}},
		})
	}
	serve(entity, feature, model.FunctionTypeHvacSystemFunctionListData, &model.HvacSystemFunctionListDataType{
		HvacSystemFunctionData: []model.HvacSystemFunctionDataType{state},
	})
}
