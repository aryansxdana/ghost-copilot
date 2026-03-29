; resources/uninstall-cleanup.nsh
; NSIS custom section: kill ghostcopilot-orchestrator.exe before uninstall (AC6)
; Included automatically by electron-builder via nsis.include config.

!macro customUnInstall
  ; Terminate the orchestrator process so its files can be deleted cleanly
  nsExec::Exec 'taskkill /F /IM ghostcopilot-orchestrator.exe /T'
  ; Brief pause to let OS release file handles
  Sleep 1000
!macroend
