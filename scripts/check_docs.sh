#!/usr/bin/env bash
set -euo pipefail

repo_root=$(cd "$(dirname "$0")/.." && pwd)
cd "$repo_root"

required_files=(
  AGENTS.md
  LICENSE
  README.md
  api/README.md
  api/v1/acceptance-vectors.json
  api/v1/kernel-fork-acceptance.json
  api/v1/retained-observation-acceptance.json
  api/v1/acceptance.md
  api/v1/kernel.md
  api/v1/serialization.md
  api/v1/graph.md
  api/v1/graph-acceptance-vectors.json
  api/v1/direction-acceptance-vectors.json
  api/v1/pack-metadata-v1.md
  api/v1/pack-metadata-v1.json
  api/v1/pack-metadata-v1.schema.json
  api/v1/element-catalog-v1.schema.json
  api/v1/element-catalog-v1.json
  api/v1/family-catalog-v1.md
  api/v1/certification-references-v1.md
  api/v1/certification-references-v1.schema.json
  api/v1/certification-references-vectors-v1.json
  api/v1/packs/thermal-hvac-v1.md
  api/v1/packs/thermal-hvac-acceptance-vectors.json
  api/v1/packs/thermal-vrf-field-dispositions-v1.md
  api/v1/packs/thermal-vrf-field-dispositions-v1.json
  api/v1/packs/storage-bms-v1.md
  api/v1/packs/storage-bms-acceptance-vectors.json
  api/v1/packs/storage-bms-contract-tables.json
  api/v1/mappings/gree-vrf-can-thermal-v1.md
  api/v1/mappings/gree-vrf-can-thermal-v1.json
  api/v1/mappings/growatt-bms-rs485-v202-storage-v1.md
  api/v1/mappings/growatt-bms-rs485-v202-storage-v1.json
  api/v1/mappings/tesla-gen3-wc3-24443-evse-current-limit-v1.md
  api/v1/mappings/tesla-gen3-wc3-24443-evse-current-limit-v1.json
  api/v1/mappings/huawei-sun2000-pv-v1.md
  api/v1/mappings/huawei-sun2000-pv-v1.json
  api/v1/mappings/huawei-luna2000-storage-v1.md
  api/v1/mappings/huawei-luna2000-storage-v1.json
  api/v1/mappings/huawei-gateway-meter-infrastructure-v1.md
  api/v1/mappings/huawei-gateway-meter-infrastructure-v1.json
  api/v1/targets/eebus-spine-1.3.0-v1.md
  api/v1/targets/eebus-spine-1.3.0-v1.json
  api/v1/targets/matter-1.7-ballot-0.9-v1.md
  api/v1/targets/matter-1.7-ballot-0.9-v1.json
  api/v1/targets/matter-1.7-ballot-0.9-source-evidence-v1.json
  api/v1/packs/pv-inverter-v1.md
  api/v1/packs/pv-inverter-acceptance-vectors.json
  api/v1/packs/evse-v1.md
  api/v1/packs/evse-acceptance-vectors.json
  api/v1/packs/infrastructure-v1.md
  api/v1/packs/infrastructure-acceptance-vectors.json
  architecture/repository-ownership-v1.md
  compatibility/donor-ledger.md
  evidence/native-documentation-owners.md
)

for file in "${required_files[@]}"; do
  if [[ ! -s "$file" ]]; then
    echo "required file is missing or empty: $file" >&2
    exit 1
  fi
done

if git grep -nE '[[:blank:]]+$' -- '*.json' '*.md' '*.py' '*.sh' '*.yml'; then
  echo "tracked documentation files contain trailing whitespace" >&2
  exit 1
fi

git diff --check

# The five longest tests run beside the others, each with its own output file.
# They only read the tree; a test that writes inside it stays in the sequence.
beside_logs=$(mktemp -d "${TMPDIR:-/tmp}/check_docs.XXXXXX")
beside_commands=()
beside_pids=()
completed=0

run_beside() {
  "$@" >"$beside_logs/${#beside_pids[@]}.log" 2>&1 &
  beside_commands+=("$*")
  beside_pids+=("$!")
}

# Runs on every exit, so each started test is waited for, printed and counted,
# also when a test in the sequence fails first.
finish_beside() {
  local status=$? failed=0 code i
  trap - EXIT
  for i in "${!beside_pids[@]}"; do
    code=0
    wait "${beside_pids[$i]}" || code=$?
    echo "--- ${beside_commands[$i]} (exit $code)"
    cat "$beside_logs/$i.log"
    if ((code != 0)); then
      failed=$((failed + 1))
    fi
  done
  echo "tests run beside the others: ${#beside_pids[@]}, failed: $failed"
  rm -r -- "$beside_logs"
  # macOS bash 3.2 reports status 0 here after an unbound variable.
  if ((status == 0 && (failed > 0 || completed == 0))); then
    status=1
  fi
  exit "$status"
}

run_beside python3 scripts/test_validate_thermal_hvac_pack_v1.py
run_beside python3 tests/test_matter161_target.py
run_beside python3 scripts/test_validate_pack_metadata_v1.py
run_beside python3 scripts/test_validate_element_catalog_v1.py
run_beside python3 scripts/test_validate_graph_v1.py
trap finish_beside EXIT
# Background jobs of a script ignore Ctrl-C, so stop them explicitly.
trap 'kill "${beside_pids[@]}" 2>/dev/null || true; exit 130' INT
trap 'kill "${beside_pids[@]}" 2>/dev/null || true; exit 143' TERM

python3 acceptance/oracle/check.py --index
python3 scripts/check_local_links.py
python3 scripts/validate_kernel_v1.py
python3 scripts/test_validate_kernel_rules.py
python3 scripts/validate_publication_kernel_fork.py
python3 scripts/test_validate_publication_kernel_fork.py
python3 scripts/validate_retained_observation_v1.py
python3 scripts/test_validate_retained_observation_v1.py
python3 scripts/check_snapshot_vector_ids.py
python3 scripts/test_check_snapshot_vector_ids.py
python3 scripts/validate_thermal_hvac_pack_v1.py
python3 scripts/validate_thermal_vrf_field_dispositions.py
python3 scripts/test_validate_thermal_vrf_field_dispositions.py
python3 scripts/validate_gree_vrf_can_thermal_mapping.py
python3 scripts/test_validate_gree_vrf_can_thermal_mapping.py
python3 scripts/validate_storage_bms_pack_v1.py
python3 scripts/test_validate_storage_bms_pack_v1.py
python3 scripts/validate_growatt_bms_rs485_v202_storage_mapping.py
python3 scripts/test_validate_growatt_bms_rs485_v202_storage_mapping.py
python3 scripts/validate_growatt_bms_can_storage_mapping.py
python3 scripts/test_validate_growatt_bms_can_storage_mapping.py
python3 scripts/validate_eebus_inbound_mapping.py
python3 scripts/test_validate_eebus_inbound_mapping.py
python3 scripts/validate_tesla_gen3_wc3_24443_evse_current_limit_mapping.py
python3 scripts/test_validate_tesla_gen3_wc3_24443_evse_current_limit_mapping.py
python3 scripts/validate_huawei_sun2000_pv_mapping.py
python3 scripts/test_validate_huawei_sun2000_pv_mapping.py
python3 scripts/validate_huawei_luna2000_storage_mapping.py
python3 scripts/test_validate_huawei_luna2000_storage_mapping.py
python3 scripts/validate_huawei_gateway_meter_infrastructure_mapping.py
python3 scripts/test_validate_huawei_gateway_meter_infrastructure_mapping.py
python3 scripts/validate_matter_17_projection_v1.py
python3 scripts/test_validate_matter_17_projection_v1.py
python3 tests/test_eebus_target.py
python3 tests/test_power_direction.py
python3 tests/test_storage_cell_voltage_contract.py
python3 tests/test_native_capture_contract.py
python3 tests/test_lifecycle_catalog_watch_contract.py
python3 tests/test_host_startup_recovery_contract.py
python3 tests/test_native_stream_contract.py
python3 scripts/validate_pv_inverter_pack_v1.py
python3 scripts/test_validate_pv_inverter_pack_v1.py
python3 scripts/validate_evse_pack_v1.py
python3 scripts/test_validate_evse_pack_v1.py
python3 scripts/validate_infrastructure_pack_v1.py
python3 scripts/test_validate_infrastructure_pack_v1.py
python3 scripts/validate_energy_management_pack_v1.py
python3 scripts/test_validate_energy_management_pack_v1.py
python3 scripts/validate_equipment_pack_v1.py
python3 scripts/test_validate_equipment_pack_v1.py
python3 scripts/validate_pack_metadata_schema_v1.py
python3 scripts/validate_pack_metadata_v1.py
python3 scripts/validate_family_catalog_v1.py
python3 scripts/test_validate_family_catalog_v1.py
python3 scripts/validate_certification_references_v1.py api/v1/certification-references-vectors-v1.json
python3 scripts/test_validate_certification_references_v1.py
python3 scripts/json_schema_subset_v1.py api/v1/element-catalog-v1.schema.json
python3 scripts/json_schema_subset_v1.py api/v1/element-catalog-v1.schema.json api/v1/element-catalog-v1.json
python3 scripts/validate_element_catalog_v1.py
python3 scripts/test_json_schema_subset_v1.py
python3 scripts/test_element_catalog_schema_v1.py
python3 scripts/validate_graph_v1.py
python3 tests/test_catalog_field_metadata_contract.py
python3 scripts/mapping_gate_graph_rules.py --self-test
python3 scripts/test_mapping_gate_graph_rules.py
completed=1
