# TR Ulusal FTA M3U

Otonom olarak 17 ulusal kamuya açık/FTA yayın adayını toplar, doğrular ve sıralı M3U üretir.

## Local use

```bash
python -m pip install -r requirements.txt
python -m unittest -v
python update_playlist.py
```

GitHub Actions every six hours refreshes `tr_ulusal.m3u` and commits only changes.

On Windows, to route requests through a specific network interface, set
`IPTV_LOCAL_ADDRESS` to that interface's IPv4 address before running the updater.
For example, in PowerShell:

```powershell
$env:IPTV_LOCAL_ADDRESS = (Get-NetIPAddress -InterfaceAlias "Wi-Fi" -AddressFamily IPv4 |
    Select-Object -First 1 -ExpandProperty IPAddress)
python update_playlist.py
```
