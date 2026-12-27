Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$url = "http://localhost:8765"

# Start Jarvis backend server silently if port 8765 isn't open
$portOpen = $false
try {
    $tcp = New-Object System.Net.Sockets.TcpClient
    $tcp.Connect("127.0.0.1", 8765)
    $tcp.Close()
    $portOpen = $true
} catch { }

$global:serverProc = $null
if (-not $portOpen) {
    $py = Join-Path $env:LOCALAPPDATA "Python\pythoncore-3.15-64\python.exe"
    if (-not (Test-Path $py)) { $py = "python" }
    $global:serverProc = Start-Process -FilePath $py -ArgumentList "server.py --no-browser" -WorkingDirectory $scriptDir -WindowStyle Hidden -PassThru
    Start-Sleep -Milliseconds 900
}

function Open-JarvisWindow {
    $edge = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    if (-not (Test-Path $edge)) { $edge = "C:\Program Files\Google\Chrome\Application\chrome.exe" }
    if (Test-Path $edge) {
        Start-Process -FilePath $edge -ArgumentList "--app=$url","--window-size=1280,820"
    } else {
        Start-Process $url
    }
}

$tray = New-Object System.Windows.Forms.NotifyIcon
$tray.Icon = [System.Drawing.SystemIcons]::Information
$tray.Text = "Jarvis Voice AI Assistant"
$tray.Visible = $true

$menu = New-Object System.Windows.Forms.ContextMenuStrip
$openItem = $menu.Items.Add("Open Jarvis HUD")
$openItem.Add_Click({ Open-JarvisWindow })

$sep = New-Object System.Windows.Forms.ToolStripSeparator
$menu.Items.Add($sep) | Out-Null

$quitItem = $menu.Items.Add("Exit Jarvis")
$quitItem.Add_Click({
    $tray.Visible = $false
    if ($global:serverProc -and -not $global:serverProc.HasExited) {
        Stop-Process -Id $global:serverProc.Id -Force -ErrorAction SilentlyContinue
    }
    [System.Windows.Forms.Application]::Exit()
})

$tray.ContextMenuStrip = $menu
$tray.Add_DoubleClick({ Open-JarvisWindow })
$tray.ShowBalloonTip(2500, "Jarvis Ready", "Double-click icon or say Hey Jarvis!", [System.Windows.Forms.ToolTipIcon]::Info)

Open-JarvisWindow
[System.Windows.Forms.Application]::Run()
