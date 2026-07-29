<#
.SYNOPSIS
    Resume the RAG stack on Kubernetes after k8s-pause.ps1.

.DESCRIPTION
    Scales every Deployment/StatefulSet in the `rag` namespace back up to the
    replica count declared in its k8s/*.yaml manifest (the same source of truth
    `kubectl apply -f k8s/` would use), waits for each rollout, then prints the
    app URL. No re-ingest needed -- the Qdrant index survived the pause on its PVC.

.EXAMPLE
    .\scripts\k8s-resume.ps1
#>

$ErrorActionPreference = 'Stop'
$Namespace = 'rag'
$RepoRoot = Split-Path -Parent $PSScriptRoot

$targets = @(
    @{ Kind = 'deployment';  Name = 'rag-api';   Manifest = 'k8s/04-api.yaml' }
    @{ Kind = 'deployment';  Name = 'rag-web';    Manifest = 'k8s/05-web.yaml' }
    @{ Kind = 'statefulset'; Name = 'qdrant';     Manifest = 'k8s/07-qdrant.yaml' }
    @{ Kind = 'deployment';  Name = 'prometheus'; Manifest = 'k8s/08-prometheus.yaml' }
    @{ Kind = 'deployment';  Name = 'grafana';    Manifest = 'k8s/09-grafana.yaml' }
)

$nsExists = kubectl get namespace $Namespace 2>$null
if (-not $nsExists) {
    Write-Output "Namespace '$Namespace' doesn't exist -- nothing to resume. Run 'kubectl apply -f k8s/' first."
    exit 1
}

Write-Output "Resuming the '$Namespace' stack (restoring replica counts from k8s/*.yaml)..."
foreach ($t in $targets) {
    $ref = "$($t.Kind)/$($t.Name)"
    $exists = kubectl get $t.Kind $t.Name -n $Namespace --ignore-not-found -o name 2>$null
    if (-not $exists) {
        Write-Output "  $ref -> not found, skipped"
        continue
    }

    $manifestPath = Join-Path $RepoRoot $t.Manifest
    $match = Select-String -Path $manifestPath -Pattern '^\s{2}replicas:\s*(\d+)' | Select-Object -First 1
    if (-not $match) {
        Write-Output "  $ref -> couldn't find 'replicas:' in $($t.Manifest), skipped"
        continue
    }
    $desired = [int]$match.Matches[0].Groups[1].Value

    kubectl scale $t.Kind $t.Name -n $Namespace --replicas=$desired | Out-Null
    Write-Output "  $ref -> $desired"
}

Write-Output ""
Write-Output "Waiting for rollouts..."
foreach ($t in $targets) {
    $exists = kubectl get $t.Kind $t.Name -n $Namespace --ignore-not-found -o name 2>$null
    if ($exists) {
        $ref = "$($t.Kind)/$($t.Name)"
        kubectl rollout status $ref -n $Namespace --timeout=180s | Out-Null
    }
}

Write-Output ""
Write-Output "Resumed. Open http://localhost/"
