package main

import (
	"archive/zip"
	"bufio"
	"bytes"
	_ "embed"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

const (
	productName          = "Produktionsliste Setup"
	installDirName       = "Produktionsliste"
	executableName       = "Produktionsliste.exe"
	uninstallBatName     = "Uninstall-Produktionsliste.bat"
	uninstallRegKey      = `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Produktionsliste`
	startMenuRelativeLnk = `Microsoft\Windows\Start Menu\Programs\Produktionsliste.lnk`
)

var appVersion = "0.0.0"

//go:embed payload/produktionsliste-win-unpacked.zip
var bundleZip []byte

func waitForEnter(message string) {
	fmt.Println(message)
	fmt.Print("Press Enter to close this window...")
	_, _ = bufio.NewReader(os.Stdin).ReadString('\n')
}

func localAppInstallRoot() (string, error) {
	if localAppData := strings.TrimSpace(os.Getenv("LOCALAPPDATA")); localAppData != "" {
		return filepath.Join(localAppData, "Programs", installDirName), nil
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(home, "AppData", "Local", "Programs", installDirName), nil
}

func desktopShortcutPath() (string, error) {
	home, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(home, "Desktop", "Produktionsliste.lnk"), nil
}

func startMenuShortcutPath() (string, error) {
	appData := strings.TrimSpace(os.Getenv("APPDATA"))
	if appData == "" {
		home, err := os.UserHomeDir()
		if err != nil {
			return "", err
		}
		appData = filepath.Join(home, "AppData", "Roaming")
	}
	return filepath.Join(appData, startMenuRelativeLnk), nil
}

func writeFileFromZip(entry *zip.File, destination string) error {
	source, err := entry.Open()
	if err != nil {
		return err
	}
	defer source.Close()

	target, err := os.OpenFile(destination, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, entry.Mode())
	if err != nil {
		return err
	}
	defer target.Close()

	_, err = io.Copy(target, source)
	return err
}

func extractBundle(destinationRoot string) error {
	reader, err := zip.NewReader(bytes.NewReader(bundleZip), int64(len(bundleZip)))
	if err != nil {
		return err
	}

	cleanRoot := filepath.Clean(destinationRoot)
	if err := os.MkdirAll(cleanRoot, 0o755); err != nil {
		return err
	}

	for _, entry := range reader.File {
		entryPath := filepath.Join(cleanRoot, entry.Name)
		cleanEntryPath := filepath.Clean(entryPath)
		if cleanEntryPath != cleanRoot && !strings.HasPrefix(cleanEntryPath, cleanRoot+string(os.PathSeparator)) {
			return fmt.Errorf("unsafe zip path: %s", entry.Name)
		}

		if entry.FileInfo().IsDir() {
			if err := os.MkdirAll(cleanEntryPath, entry.Mode()); err != nil {
				return err
			}
			continue
		}

		if err := os.MkdirAll(filepath.Dir(cleanEntryPath), 0o755); err != nil {
			return err
		}
		if err := writeFileFromZip(entry, cleanEntryPath); err != nil {
			return err
		}
	}

	return nil
}

func resolveAppRoot(installRoot string) (string, error) {
	directLauncher := filepath.Join(installRoot, executableName)
	if _, err := os.Stat(directLauncher); err == nil {
		return installRoot, nil
	}

	entries, err := os.ReadDir(installRoot)
	if err != nil {
		return "", err
	}

	for _, entry := range entries {
		if !entry.IsDir() {
			continue
		}
		candidateRoot := filepath.Join(installRoot, entry.Name())
		candidateLauncher := filepath.Join(candidateRoot, executableName)
		if _, err := os.Stat(candidateLauncher); err == nil {
			return candidateRoot, nil
		}
	}

	return "", os.ErrNotExist
}

func runPowerShell(script string) error {
	command := exec.Command("powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script)
	return command.Run()
}

func escapePowerShell(value string) string {
	return strings.ReplaceAll(value, "'", "''")
}

func createShortcut(shortcutPath string, targetPath string, workingDirectory string) error {
	if err := os.MkdirAll(filepath.Dir(shortcutPath), 0o755); err != nil {
		return err
	}
	script := fmt.Sprintf(
		"$WshShell = New-Object -ComObject WScript.Shell; "+
			"$Shortcut = $WshShell.CreateShortcut('%s'); "+
			"$Shortcut.TargetPath = '%s'; "+
			"$Shortcut.WorkingDirectory = '%s'; "+
			"$Shortcut.IconLocation = '%s,0'; "+
			"$Shortcut.Save();",
		escapePowerShell(shortcutPath),
		escapePowerShell(targetPath),
		escapePowerShell(workingDirectory),
		escapePowerShell(targetPath),
	)
	return runPowerShell(script)
}

func writeUninstaller(removeRoot string, uninstallPath string, desktopPath string, startMenuPath string) error {
	contents := fmt.Sprintf(
		"@echo off\r\n"+
			"setlocal\r\n"+
			"taskkill /IM \"%s\" /F >nul 2>nul\r\n"+
			"set \"APP_ROOT=%s\"\r\n"+
			"set \"DESKTOP_LINK=%s\"\r\n"+
			"set \"START_MENU_LINK=%s\"\r\n"+
			"set \"REMOVE_CMD=%%TEMP%%\\produktionsliste-uninstall.cmd\"\r\n"+
			"> \"%%REMOVE_CMD%%\" echo @echo off\r\n"+
			">> \"%%REMOVE_CMD%%\" echo ping 127.0.0.1 -n 2 ^>nul\r\n"+
			">> \"%%REMOVE_CMD%%\" echo del /f /q \"%%DESKTOP_LINK%%\" ^>nul 2^>nul\r\n"+
			">> \"%%REMOVE_CMD%%\" echo del /f /q \"%%START_MENU_LINK%%\" ^>nul 2^>nul\r\n"+
			">> \"%%REMOVE_CMD%%\" echo reg delete \"%s\" /f ^>nul 2^>nul\r\n"+
			">> \"%%REMOVE_CMD%%\" echo rmdir /s /q \"%%APP_ROOT%%\"\r\n"+
			">> \"%%REMOVE_CMD%%\" echo del /f /q \"%%%%~f0\" ^>nul 2^>nul\r\n"+
			"start \"\" cmd /c \"%%REMOVE_CMD%%\"\r\n"+
			"exit /b 0\r\n",
		executableName,
		removeRoot,
		desktopPath,
		startMenuPath,
		uninstallRegKey,
	)
	return os.WriteFile(uninstallPath, []byte(contents), 0o755)
}

func registerUninstallEntry(appRoot string, uninstallPath string) error {
	commands := [][]string{
		{"reg", "add", uninstallRegKey, "/v", "DisplayName", "/t", "REG_SZ", "/d", "Produktionsliste", "/f"},
		{"reg", "add", uninstallRegKey, "/v", "DisplayVersion", "/t", "REG_SZ", "/d", appVersion, "/f"},
		{"reg", "add", uninstallRegKey, "/v", "Publisher", "/t", "REG_SZ", "/d", "Codex", "/f"},
		{"reg", "add", uninstallRegKey, "/v", "InstallLocation", "/t", "REG_SZ", "/d", appRoot, "/f"},
		{"reg", "add", uninstallRegKey, "/v", "DisplayIcon", "/t", "REG_SZ", "/d", filepath.Join(appRoot, executableName), "/f"},
		{"reg", "add", uninstallRegKey, "/v", "UninstallString", "/t", "REG_SZ", "/d", uninstallPath, "/f"},
		{"reg", "add", uninstallRegKey, "/v", "NoModify", "/t", "REG_DWORD", "/d", "1", "/f"},
		{"reg", "add", uninstallRegKey, "/v", "NoRepair", "/t", "REG_DWORD", "/d", "1", "/f"},
	}

	for _, command := range commands {
		if err := exec.Command(command[0], command[1:]...).Run(); err != nil {
			return err
		}
	}
	return nil
}

func launchApp(appRoot string) error {
	command := exec.Command("cmd", "/c", "start", "", executableName)
	command.Dir = appRoot
	return command.Run()
}

func main() {
	fmt.Println(productName)
	fmt.Println("Installing Produktionsliste for the current Windows user.")
	fmt.Println()

	installRoot, err := localAppInstallRoot()
	if err != nil {
		waitForEnter(fmt.Sprintf("Could not resolve the install directory: %v", err))
		os.Exit(1)
	}

	if err := os.MkdirAll(installRoot, 0o755); err != nil {
		waitForEnter(fmt.Sprintf("Could not prepare the install directory: %v", err))
		os.Exit(1)
	}

	fmt.Printf("Installing to:\n%s\n\n", installRoot)
	if err := extractBundle(installRoot); err != nil {
		waitForEnter(fmt.Sprintf("Could not extract the packaged app: %v", err))
		os.Exit(1)
	}

	appRoot, err := resolveAppRoot(installRoot)
	if err != nil {
		waitForEnter(fmt.Sprintf("Could not locate the installed app: %v", err))
		os.Exit(1)
	}

	desktopPath, err := desktopShortcutPath()
	if err != nil {
		waitForEnter(fmt.Sprintf("Could not resolve the desktop shortcut path: %v", err))
		os.Exit(1)
	}
	startMenuPath, err := startMenuShortcutPath()
	if err != nil {
		waitForEnter(fmt.Sprintf("Could not resolve the Start Menu shortcut path: %v", err))
		os.Exit(1)
	}

	targetExe := filepath.Join(appRoot, executableName)
	if err := createShortcut(desktopPath, targetExe, appRoot); err != nil {
		waitForEnter(fmt.Sprintf("Could not create the desktop shortcut: %v", err))
		os.Exit(1)
	}
	if err := createShortcut(startMenuPath, targetExe, appRoot); err != nil {
		waitForEnter(fmt.Sprintf("Could not create the Start Menu shortcut: %v", err))
		os.Exit(1)
	}

	uninstallPath := filepath.Join(appRoot, uninstallBatName)
	if err := writeUninstaller(installRoot, uninstallPath, desktopPath, startMenuPath); err != nil {
		waitForEnter(fmt.Sprintf("Could not create the uninstall script: %v", err))
		os.Exit(1)
	}
	if err := registerUninstallEntry(appRoot, uninstallPath); err != nil {
		waitForEnter(fmt.Sprintf("Could not register the uninstall entry: %v", err))
		os.Exit(1)
	}

	if err := launchApp(appRoot); err != nil {
		waitForEnter(fmt.Sprintf("The app was installed but could not be started automatically: %v", err))
		os.Exit(1)
	}

	fmt.Println("Produktionsliste was installed successfully.")
	fmt.Println("Desktop and Start Menu shortcuts were created.")
}
