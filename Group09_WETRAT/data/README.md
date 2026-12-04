# data/

The app needs no data files to run: synthetic mode (`--synthetic`) draws its own test figure, and the tests build their own skeletons.

| File | What it is |
|---|---|
| `example_squat_trials.csv` | Real output of the app: the three squat reps it counted and saved while running the synthetic demo for 12 seconds. No real person is in it. The columns are the ones `squat_coach.py` writes. |

**To see a filled-in history without exercising:** copy the file into `src/` under the name the app uses, then open the patient dashboard. The rows are assigned to the patient who signs in.

```bash
cp data/example_squat_trials.csv src/squat_trials.csv     # replaces any squat results already there
```
