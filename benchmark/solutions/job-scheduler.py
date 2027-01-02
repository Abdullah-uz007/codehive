import sys

first, *rest = [line.split() for line in sys.stdin if line.strip()]
free = list(range(1, int(first[1]) + 1))
jobs = {}
for parts in rest:
    jobs[parts[1]] = {
        "arrival": int(parts[2]), "duration": int(parts[3]), "priority": int(parts[4]),
        "after": parts[6].split(",") if len(parts) > 6 else [],
    }

finished, waiting, running = {}, dict(jobs), []  # running: (end, worker, name)
waits = []


def ready_at(job):
    """When the job became or becomes ready, or None if that isn't known yet."""
    if any(name not in finished for name in job["after"]):
        return None
    return max([job["arrival"], *(finished[name] for name in job["after"])])


now = 0
while True:
    for entry in [r for r in running if r[0] == now]:
        running.remove(entry)
        finished[entry[2]] = now
        free.append(entry[1])
    free.sort()
    ready = {n: t for n, job in waiting.items() if (t := ready_at(job)) is not None and t <= now}
    while free and ready:
        name = min(ready, key=lambda n: (
            -(jobs[n]["priority"] + (now - ready[n]) // 10), jobs[n]["arrival"], n))
        worker = free.pop(0)
        print(f"{now} worker {worker} starts {name}")
        waits.append(now - ready.pop(name))
        running.append((now + waiting.pop(name)["duration"], worker, name))
    later = [r[0] for r in running]
    later += [t for job in waiting.values() if (t := ready_at(job)) is not None and t > now]
    if not later:
        break
    now = min(later)

print("finished at", max(finished.values(), default=0))
print(f"average wait: {sum(waits) / len(waits) if waits else 0:.2f}")
if waiting:
    print("stuck:", ", ".join(sorted(waiting)))
    sys.exit(1)
