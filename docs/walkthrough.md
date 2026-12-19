# RoboCell-X demo walkthrough

[Watch the captioned demo](demo.mp4) or open `docs/index.html` locally to jump between chapters.

| Video time | What to watch |
| --- | --- |
| 00:00 | The shuttle carries a flange into view. OpenCV finds six bores and estimates the center for pickup. |
| 00:08 | The second part has five bores. The controller routes it to the reject tray. |
| 00:14 | The third part has six bores, but one is outside the radial tolerance. A simulated vacuum failure then prevents lift. |
| 00:17 | Reset clears the fault and leaves the controller paused. A separate start command retries the same part. |
| 00:21 | The controller verifies the landing and retracts the tool before it counts the part. |

## Reproduce the fault

Start `python3 -m robocell run --seed 1` and press **V** during indexing. After the seal timeout, press **R** and then **Space**. Check the event log and part serial number to confirm that the controller retried the pickup.

## Inspect the results

The [benchmark](benchmark/cycles.csv) is a separate 100-part run without injected faults. Compare `fixed_error_mm` and `detection_error_mm` to see how vision changes targeting for each arrival. The robot executes only the vision-guided pick. The `placement_error_mm` column measures the resulting landing against the selected tray.
