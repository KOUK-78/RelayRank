"""Per-process counters. Never label metrics with prompts, credentials, paths or run IDs."""
from collections import Counter, deque
from math import ceil
from threading import Lock
from time import perf_counter

from fastapi import Response
from prometheus_client import CollectorRegistry, Counter as Metric, Gauge, Histogram, generate_latest
from prometheus_client.exposition import CONTENT_TYPE_LATEST


def percentile(values, fraction):
    if not 0 < fraction <= 1:
        raise ValueError("Expected a percentile between zero and one")
    return sorted(values)[ceil(fraction * len(values))-1] if values else None


class Monitor:
    def __init__(self):
        self.registry=CollectorRegistry()
        self.lock=Lock()
        self.total=0
        self.errors=0
        self.latencies=deque(maxlen=256)
        self.outcomes=Counter()
        self.requests=Metric("relayrank_http_requests","HTTP requests",["route","status"],registry=self.registry)
        self.elapsed=Histogram("relayrank_http_seconds","Server handling time",["route"],
                               buckets=(.001,.005,.01,.025,.05,.1,.25,.5,1,2,5,15,60,300),
                               registry=self.registry)
        self.runs=Metric("relayrank_runs","Terminal decisions",["mode","state"],registry=self.registry)
        self.calls=Metric("relayrank_calls","Model attempts, including archived attempts",["mode"],registry=self.registry)

    def record(self,mode,state,calls):
        with self.lock:
            self.outcomes[mode,state]+=1
            self.runs.labels(mode,state).inc()
            self.calls.labels(mode).inc(calls)

    def summary(self):
        with self.lock:
            return {"requests":self.total,"server_errors":self.errors,"window":len(self.latencies),
                    "p95_ms":percentile(self.latencies,.95),
                    "outcomes":[dict(mode=k[0],state=k[1],count=v) for k,v in sorted(self.outcomes.items())]}

    def attach(self,app,route,depth):
        app.state.monitor=self
        queue=Gauge("relayrank_queue_depth","Queued work",registry=self.registry)
        queue.set_function(depth)

        @app.middleware("http")
        async def measure(request,call_next):
            start=perf_counter()
            code=500
            try:
                response=await call_next(request)
                code=response.status_code
                return response
            finally:
                name=getattr(request.scope.get("route"),"path","unmatched")
                seconds=perf_counter()-start
                if name != route:
                    self.requests.labels(name,str(code)).inc()
                    self.elapsed.labels(name).observe(seconds)
                    with self.lock:
                        self.total+=1
                        self.errors+=int(code>=500)
                        self.latencies.append(round(seconds*1000,3))

        @app.get(route)
        def metrics_export():
            return Response(generate_latest(self.registry),headers={"Content-Type":CONTENT_TYPE_LATEST})
