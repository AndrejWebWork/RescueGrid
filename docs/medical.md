# RESCUE MED

Synthetic hospital status, casualty routing and stock suggestions. Nothing here dispatches an ambulance or reads a live bed board.

## Integration with `plan()`

`plan(name, request)` is unchanged. It assigns evacuation groups only and the evacuation validator checks that plan.

`plan_with_medical(name, request, case, scenario)` calls `plan()` first, then `run_medical` on the same network. Road closures already present on the evacuation frames are closed for medical routes. The medical validator in `app/validation/medical.py` does not import the solver or AHEA.

The Balkan catalogue is not stored on `Scenario`, so the evacuation content hashes stay as they were. `case_for` returns it only when `network_id` is `balkan-corridors`. Specialty matching, open beds and reported failures run inside that medical clock. If the Skopje stand-in is reported down, the next feasible specialty centre can be in another country. The assignment `reason` says why. That sentence is not a transfer order.

## Balkan research catalogue

`app/medical/balkan_catalog.py` holds the stand-in list. `app/ingestion/balkan.py` is the coarse corridor graph. Coordinates are rounded city centres. Beds, ICU, theatres, trauma level and helicopter flags are round synthetic estimates. Alembic `0004_balkan_hospitals` adds those columns. A hospital with no specialty list remains a legacy local clinic and still accepts every injury, which is how the toy M01–M03 cases keep their previous results.

A Skopje run attaches the medical result on the same response. Toy exercises have no medical case, so their evacuation results stay as they were.

## Checklist

| Piece | State |
| --- | --- |
| Domain models: Hospital, MedicalResource, CasualtyGroup, MedicalAssignment, MedicalTransfer | Added in `app/domain/medical.py` |
| PostGIS migration Alembic `0003_rescue_med` | Written. Not executed here. The catalog uses PostGIS when `DATABASE_URL` connects, and memory otherwise. Medical rows stay on the portable writer until a later pass |
| Portable SQL rows and `save_medical_case` | Added. The API does not call them on each run |
| Hospital status from reported failures | Reported time only. A failure is hidden until `report_at_s` |
| Sequential routing after AHEA | Critical aggregates avoid a failed ICU and record `diverted_from` |
| Resource grid | Shortage alerts and suggested shifts. Suggestions are not executed |
| Hospital failure modes | `beds`, `icu`, `staff`, `equipment`, `access` |
| Overload indicator | Projected occupancy / open beds, high at 0.9. Not a clinical forecast |
| Event types | `hospital_failure`, `casualty_surge`, `resource_shortage` on the medical clock |
| Command center panels | Hospital status, medical transfers, resource alerts |
| Metrics | Utilization, unmet medical demand, transfer success, ICU utilization, shortage count, overload flags |
| Independent medical validator | Beds, ICU, route, closure, and aggregate size |

## Evidence exercises

`make evidence` adds block `medical` to the same package. The road exercise for M01–M03 is quiet toy S00, so the evacuation population check stays the one already measured. The casualty counts are a separate aggregate.

| Family | What it changes | What the model is expected to show |
| --- | --- | --- |
| M01 | Nearer ICU fails and is reported at once | 3 critical people diverted, unmet medical demand 0 |
| M02 | 10 people, 6 open beds | unmet 4, both hospitals full, validation still accepts because the extra people are not assigned |
| M03 | Base 4 plus a reported surge of 24, and a blood-unit shortage | demand 28, served 20, unmet 8, one shortage alert and one suggestion that is not shipped |

Claims C6–C8 in `docs/eureka/claim-evidence-matrix.csv` are filled from those rows. They are toy measurements, not a clinical result.

## Limits

Casualty groups are aggregates. Diversion restarts at the origin; an ambulance already on a road is not tracked. Stock suggestions are not shipments. Hospital names on the Skopje schematic are node labels, not operating hospitals.
