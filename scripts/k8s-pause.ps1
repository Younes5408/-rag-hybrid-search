<#
.SYNOPSIS
    Pause the RAG stack on Kubernetes to free up local machine resources.

.DESCRIPTION
    Scales every Deployment/StatefulSet in the `rag` namespace to 0 replicas.
    This is the standard Kubernetes way to "stop" a workload: with 0 desired
    replicas there is nothing to restart, so it will NOT auto-relaunch the way
    stopping a container directly does. Nothing is deleted -- the Qdrant index,
    Prometheus config, Grafana dashboards, and the `rag-secrets`/config all stay
    intact on their PVCs/ConfigMaps, so `k8s-resume.ps1` brings everything back
    exactly as it was (no re-ingest needed).

    Self-healing (a crashed pod getting replaced) is a property of any
    Deployment/StatefulSet running with replicas > 0 -- pausing doesn't disable
    that mechanism, it just means there's nothing running for it to act on.
    The moment you resume, self-healing is back automatically.

.EXAMPLE
    .\scripts\k8s-pause.ps1
#>

$ErrorActionPreference = 'Stop'
$Namespace = 'rag'

$targets = @(
    @{ Kind = 'deployment';  Name = 'rag-api' }
    @{ Kind = 'deployment';  Name = 'rag-web' }
    @{ Kind = 'deployment';  Name = 'prometheus' }
    @{ Kind = 'deployment';  Name = 'grafana' }
    @{ Kind = 'statefulset'; Name = 'qdrant' }
)

$nsExists = kubectl get namespace $Namespace 2>$null
if (-not $nsExists) {
    Write-Output "Namespace '$Namespace' doesn't exist -- nothing to pause."
    exit 0
}

Write-Output "Pausing the '$Namespace' stack (scaling everything to 0 replicas)..."
foreach ($t in $targets) {
    $ref = "$($t.Kind)/$($t.Name)"
    $exists = kubectl get $t.Kind $t.Name -n $Namespace --ignore-not-found -o name 2>$null
    if ($exists) {
        kubectl scale $t.Kind $t.Name -n $Namespace --replicas=0 | Out-Null
        Write-Output "  $ref -> 0"
    } else {
        Write-Output "  $ref -> not found, skipped"
    }
}

Write-Output ""
Write-Output "Paused. Data (Qdrant index, dashboards, secrets/config) is untouched."
Write-Output "Resume any time with: .\scripts\k8s-resume.ps1"
