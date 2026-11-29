# Q-TRUST demo checklist (real IBM hardware)

## Before the presentation (do this first, it takes about 10 minutes)
1. `pip install -U -r requirements.txt` (Qiskit 2.x is required).
2. Get your IBM Quantum **API key**: quantum.cloud.ibm.com -> dashboard -> API key.
3. `python run_hardware_job.py --check` -> should print "Connected" and a list of real devices.
4. Submit at least two jobs so results are ready and saved:
   * `python run_hardware_job.py --state "|+>" --wait`
   * `python run_hardware_job.py --state "|0>" --attack ir --p 1.0 --wait`
   (If a queue is long, drop `--wait`; the job keeps running on IBM. Fetch it later from the app.)
5. `streamlit run app.py` -> Simulator vs Real Device -> Saved runs -> **Load**. Confirm the 3-column comparison shows.

## At the presentation
* Put `IBM_QUANTUM_TOKEN` in `.env`; the page connects automatically.
* The ticked simulators (Aer, FakeManilaV2, or both) run automatically in Step 4 (change the settings to see them update), then *Submit to real IBM quantum computer* to show a live job ID and status.
* While the live job queues, **Load a saved run** so the comparison is on screen immediately.
* The job ID is on the Results page; it can be matched in the IBM Quantum dashboard as proof of a real run.

## If something goes wrong
| Symptom | What to do |
| :---- | :---- |
| "No IBM Quantum API key found" | Set `IBM_QUANTUM_TOKEN` in `.env` and restart the app |
| "Could not connect ... valid API token" | Key mistyped or expired; create a new one in the IBM dashboard |
| Asks for an instance | Copy the CRN from the IBM dashboard into *Instance / CRN* (or `IBM_QUANTUM_INSTANCE`) |
| Job stays QUEUED | Normal on a free plan. Use a saved run for the demo; the live job keeps running |
| "no operational real device available" | Allowance used up or all devices offline; use a saved run |
| No Wi-Fi | Simulators still work; load a saved run |

## What to say about the results
* Real fidelity is lower than the simulator's: noise plus routing overhead on the chip.
* CHSH S above 2 on the real device = entanglement survived real noise.
* Compare the FakeManilaV2 column with the real column: how good is the software noise model?
