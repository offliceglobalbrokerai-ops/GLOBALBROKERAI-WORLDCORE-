"""Read-only local resource inventory and infrastructure diagnostics for OMEGA."""
from __future__ import annotations
import os, platform, shutil
from typing import Any
from worldcore.omega_resource_function_registry import OMEGA_RESOURCE_CENTER_ID
class OmegaResourceFunctionRuntime:
    """Inspect measurable local resources; never allocate, resize, or mutate them."""
    def __init__(self, omega: Any) -> None:
        self.omega=omega; self.registry=omega.resource_function_registry
    def list_capabilities(self) -> dict[str, Any]:
        items=self.registry.list_subfunctions()
        return {"parent_function_id":OMEGA_RESOURCE_CENTER_ID,"total":len(items),"implemented":len(items),
            "execution_mode":"native_local_read_only_resource_inventory","resource_allocation_enabled":False,
            "infrastructure_mutations_enabled":False,"backup_operations_enabled":False,
            "external_cloud_access_enabled":False,"human_approval_required_for_changes":True,"capabilities":items}
    @staticmethod
    def _limit(payload: dict[str, Any]) -> int:
        value=payload.get("limit",100)
        if isinstance(value,bool) or not isinstance(value,int) or not 1<=value<=500:
            raise ValueError("limit must be an integer between 1 and 500")
        return value
    def _snapshot(self) -> dict[str, Any]:
        kernel=self.omega.kernel; modules=kernel.list_modules(); db=str(kernel.store.database_path)
        root=os.path.dirname(os.path.abspath(db)) if db!=":memory:" else os.getcwd()
        disk=shutil.disk_usage(root); total=available=None
        if hasattr(os,"sysconf"):
            try:
                page=os.sysconf("SC_PAGE_SIZE"); total=page*os.sysconf("SC_PHYS_PAGES")
                available=page*os.sysconf("SC_AVPHYS_PAGES")
            except (OSError,ValueError,TypeError): pass
        try: load=list(os.getloadavg())
        except (AttributeError,OSError): load=None
        return {"host":{"platform":platform.platform(),"system":platform.system(),"machine":platform.machine(),
                "python_version":platform.python_version()},
            "cpu":{"logical_cpu_count":os.cpu_count(),"load_average":load},
            "memory":{"total_bytes":total,"available_bytes":available,"measurement_available":total is not None},
            "storage":{"root":root,"total_bytes":disk.total,"used_bytes":disk.used,"free_bytes":disk.free,
                "usage_percent":round(disk.used/disk.total*100,2) if disk.total else None},
            "kernel":{"health":kernel.health.report(),"module_count":len(modules),
                "enabled_module_count":sum(m.state.value=="enabled" for m in modules),
                "modules":[{"module_id":m.module_id,"version":m.version,"state":m.state.value} for m in modules]},
            "measurement_scope":"local_process_host_and_kernel_metadata","remote_infrastructure_measured":False}
    def execute(self,function_id:str,payload:dict[str,Any]|None=None)->dict[str,Any]:
        if not isinstance(function_id,str): raise TypeError("function_id must be text")
        data={} if payload is None else payload
        if not isinstance(data,dict) or len(data)>32: raise ValueError("payload must be an object with at most 32 fields")
        item=self.registry.get_subfunction(function_id)
        if item is None: raise KeyError("Unknown OMEGA Resource Center subfunction")
        limit=self._limit(data); snap=self._snapshot(); seq=item["sequence"]
        upper=((seq-1)//10+1)*10
        category=("inventory","monitoring","capacity","environments","availability","allocation_plan",
                  "limits","backup_review","risk_review","report")[(upper//10)-1]
        details={"inventory":snap,"monitoring":{k:snap[k] for k in ("cpu","memory","storage","kernel")},
            "capacity":{k:snap[k] for k in ("cpu","memory","storage")},"environments":snap["host"],
            "availability":snap["kernel"]["health"],
            "allocation_plan":{"requested":data.get("requested_resources",{}),"allocation_performed":False,
                "recommendation":"collect workload baseline and submit a reviewed allocation request"},
            "limits":{"configured_limits":data.get("limits",{}),"limit_enforcement_changed":False,"policy_changed":False},
            "backup_review":{"backup_metadata_supplied":bool(data.get("backup_metadata")),"backup_performed":False,
                "restore_performed":False,"restore_verified":False},
            "risk_review":{"resource_snapshot":{k:snap[k] for k in ("cpu","memory","storage")},"automatic_remediation":False},
            "report":{"resource_snapshot":snap,"capability_catalog":self.list_capabilities()}}
        result={"requested_capability":item["name"],"category":category,"resource_data":details[category],
            "resource_snapshot":snap,"limit":limit,"resource_allocation_performed":False,
            "infrastructure_changed":False,"backup_performed":False,"external_connection_opened":False,
            "human_approval_required":True}
        self.omega.kernel.record_event("omega.resource.subfunction.executed",
            {"function_id":function_id,"sequence":seq,"category":category,"mutation_applied":False},
            actor_id=str(data.get("actor","omega"))[:120])
        return {"function_id":function_id,"parent_function_id":OMEGA_RESOURCE_CENTER_ID,"name":item["name"],
            "status":"completed","executed":True,"execution_authorized":False,"mutation_applied":False,"result":result}
