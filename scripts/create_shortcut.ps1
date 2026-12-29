$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Desktop = [Environment]::GetFolderPath('DesktopDirectory')
if (-not $Desktop -or -not (Test-Path -LiteralPath $Desktop -PathType Container)) {
    throw 'Desktop folder is unavailable.'
}
$Link = Join-Path $Desktop 'РезняБот.lnk'
$Shell = New-Object -ComObject WScript.Shell
$Shortcut = $Shell.CreateShortcut($Link)
$Shortcut.TargetPath = Join-Path $env:SystemRoot 'System32\wscript.exe'
$Shortcut.Arguments = '"' + (Join-Path $PSScriptRoot 'launch.vbs') + '"'
$Shortcut.WorkingDirectory = $Root
$Shortcut.IconLocation = (Join-Path $Root 'clipbot\assets\reznyabot.ico') + ',0'
$Shortcut.Description = 'РезняБот — локальные нарезки'
$Shortcut.WindowStyle = 1
$Shortcut.Save()
Write-Output 'Desktop shortcut created.'
# Match the application's explicit AppUserModelID for taskbar grouping.
# WScript.Shell does not expose this optional Windows Shell Link property.
try {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

public static class ReznyaLink {
    [StructLayout(LayoutKind.Sequential)]
    struct Key { public Guid fmtid; public uint pid; }
    [StructLayout(LayoutKind.Explicit, Size=24)]
    struct Value {
        [FieldOffset(0)] public ushort vt;
        [FieldOffset(8)] public IntPtr ptr;
    }
    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Store {
        void GetCount(out uint count);
        void GetAt(uint index, out Key key);
        void GetValue(ref Key key, out Value value);
        void SetValue(ref Key key, ref Value value);
        void Commit();
    }
    [DllImport("ole32.dll")] static extern int PropVariantClear(ref Value value);
    public static void SetId(string path, string id) {
        object link = Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("00021401-0000-0000-C000-000000000046")));
        try {
            var file = (IPersistFile)link;
            file.Load(path, 2);
            var store = (Store)link;
            var key = new Key { fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), pid = 5 };
            var value = new Value { vt = 31, ptr = Marshal.StringToCoTaskMemUni(id) };
            try { store.SetValue(ref key, ref value); store.Commit(); file.Save(path, true); }
            finally { PropVariantClear(ref value); }
        } finally { Marshal.FinalReleaseComObject(link); }
    }
}
'@
    [ReznyaLink]::SetId($Link, 'ReznyaBot.Desktop')
    Write-Output 'Taskbar identity assigned.'
} catch {
    Write-Warning ('Shortcut created; taskbar grouping property unavailable: ' + $_.Exception.Message)
}
