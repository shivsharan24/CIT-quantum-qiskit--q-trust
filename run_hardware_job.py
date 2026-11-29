"""Command-line runner: submit the Q-TRUST experiment to a real IBM quantum computer.

Use this BEFORE the presentation so the result is already saved (in ./saved_runs) and can be
loaded instantly in the app if the IBM queue is slow on the day.

Examples
--------
Check the key and list devices (uses no quantum time):
    python run_hardware_job.py --check

Run |+> with no eavesdropper, wait for the result:
    python run_hardware_job.py --state "|+>" --wait

Run with a full intercept-and-resend attack, on a named device, but don't wait:
    python run_hardware_job.py --state "|0>" --attack ir --p 1.0 --backend ibm_xxx

The key is read from the IBM_QUANTUM_TOKEN environment variable / .env file, or --token.
"""

import argparse
import math
import sys
import time

from quantum.ibm_runtime import (
    HardwareUnavailableError,
    RuntimeExecutor,
    connect,
    list_real_backends,
    pick_backend,
)
from simulation.hardware_runner import (
    RunConfig,
    build_circuits,
    build_plan,
    finish_pending,
    new_pending_record,
    save_record,
)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--token", help="IBM Quantum API key (default: IBM_QUANTUM_TOKEN / .env)")
    ap.add_argument("--instance", help="Instance / CRN (optional)")
    ap.add_argument("--backend", help="Device name (default: least busy)")
    ap.add_argument("--check", action="store_true", help="Only test the key and list devices")
    ap.add_argument("--state", default="|+>", choices=["|0>", "|1>", "|+>", "|->"])
    ap.add_argument("--attack", default="none", choices=["none", "ir", "ent"],
                    help="none | ir (intercept-and-resend) | ent (entangling)")
    ap.add_argument("--p", type=float, default=1.0, help="interception probability for --attack ir")
    ap.add_argument("--theta", type=float, default=math.pi, help="angle (rad) for --attack ent")
    ap.add_argument("--shots", type=int, default=2000, help="shots per circuit")
    ap.add_argument("--wait", action="store_true", help="wait for the job and save the analysed result")
    args = ap.parse_args()

    try:
        service = connect(args.token, args.instance)
        infos = list_real_backends(service)
        print(f"Connected. {len(infos)} real device(s) available:")
        for b in infos:
            print(f"  {b.name:22s} {b.num_qubits:4d} qubits   queue: {b.pending_jobs}")
        if args.check:
            return 0
        if not infos:
            print("No operational real device available.")
            return 1

        attack = {"none": None, "ir": "Intercept-and-Resend", "ent": "Entangling Interaction"}[args.attack]
        cfg = RunConfig(args.state, attack, args.p if attack == "Intercept-and-Resend" else 0.0,
                        args.theta if attack == "Entangling Interaction" else 0.0, args.shots)
        plan = build_plan(cfg)
        backend = pick_backend(service, args.backend)
        executor = RuntimeExecutor(backend, f"IBM Quantum: {backend.name}", is_real=True)
        print(f"\nSubmitting {len(plan)} circuits ({sum(e['shots'] for e in plan):,} shots) to {backend.name} ...")
        job, stats = executor.submit(build_circuits(cfg, plan), [e["shots"] for e in plan])
        record = new_pending_record(cfg, plan, executor, executor.job_id(job), stats)
        path = save_record(record)
        print(f"Job ID: {record['job_id']}\nSaved: {path}")

        if not args.wait:
            print("Not waiting. Open the app -> 'Simulator vs Real Device' -> Saved runs -> Fetch.")
            return 0

        print("Waiting for the job (Ctrl+C is safe: the job keeps running on IBM) ...")
        last = None
        while True:
            status = RuntimeExecutor.status(job)
            if status != last:
                print(f"  status: {status}")
                last = status
            if status == "DONE":
                break
            if status in ("ERROR", "CANCELLED", "FAILED"):
                print("Job did not complete.")
                return 1
            time.sleep(10)
        raw, qpu = RuntimeExecutor.collect(job, len(plan))
        result = finish_pending(record, raw, qpu)
        save_record(record)
        print(f"\nDone. fidelity={result['group_a']['teleportation_fidelity']}  "
              f"Bell={result['group_b']['bell_state_fidelity']}  S={result['group_b']['chsh_value']}  "
              f"QPU seconds={qpu}")
        print(f"Saved: {path}")
        return 0
    except HardwareUnavailableError as exc:
        print(f"ERROR: {exc}")
        return 1
    except KeyboardInterrupt:
        print("\nStopped waiting. The job continues on IBM; fetch it later from the app.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
