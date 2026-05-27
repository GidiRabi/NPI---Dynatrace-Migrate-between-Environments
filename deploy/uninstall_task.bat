@echo off
schtasks /End    /TN "NPI"
schtasks /Delete /TN "NPI" /F
