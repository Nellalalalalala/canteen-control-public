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
	"time"
)

const (
	productName    = "Canteen Control Host Migration"
	targetDirName  = "CanteenControlHost"
	launcherName   = "start-host-windows.bat"
	payloadZipName = "payload/canteen-control-host-windows.zip"
)

//go:embed payload/canteen-control-host-windows.zip
var bundleZip []byte

func waitForEnter(message string) {
	fmt.Println(message)
	fmt.Print("Press Enter to close this window...")
	_, _ = bufio.NewReader(os.Stdin).ReadString('\n')
}

func targetRoot() (string, error) {
	if localAppData := strings.TrimSpace(os.Getenv("LOCALAPPDATA")); localAppData != "" {
		return filepath.Join(localAppData, targetDirName), nil
	}

	home, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(home, "AppData", "Local", targetDirName), nil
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

func extractBundle(destinationRoot string) (string, error) {
	reader, err := zip.NewReader(bytes.NewReader(bundleZip), int64(len(bundleZip)))
	if err != nil {
		return "", err
	}

	cleanRoot := filepath.Clean(destinationRoot)
	if err := os.MkdirAll(cleanRoot, 0o755); err != nil {
		return "", err
	}

	topLevelRoots := map[string]struct{}{}
	for _, entry := range reader.File {
		entryPath := filepath.Join(cleanRoot, entry.Name)
		cleanEntryPath := filepath.Clean(entryPath)
		if cleanEntryPath != cleanRoot && !strings.HasPrefix(cleanEntryPath, cleanRoot+string(os.PathSeparator)) {
			return "", fmt.Errorf("unsafe zip path: %s", entry.Name)
		}

		trimmedName := strings.Trim(strings.ReplaceAll(entry.Name, "\\", "/"), "/")
		if trimmedName != "" {
			parts := strings.SplitN(trimmedName, "/", 2)
			if parts[0] != "" {
				topLevelRoots[parts[0]] = struct{}{}
			}
		}

		if entry.FileInfo().IsDir() {
			if err := os.MkdirAll(cleanEntryPath, entry.Mode()); err != nil {
				return "", err
			}
			continue
		}

		if err := os.MkdirAll(filepath.Dir(cleanEntryPath), 0o755); err != nil {
			return "", err
		}
		if err := writeFileFromZip(entry, cleanEntryPath); err != nil {
			return "", err
		}
	}

	directLauncher := filepath.Join(cleanRoot, launcherName)
	if _, err := os.Stat(directLauncher); err == nil {
		return cleanRoot, nil
	}

	if len(topLevelRoots) == 1 {
		for rootName := range topLevelRoots {
			candidateRoot := filepath.Join(cleanRoot, rootName)
			candidateLauncher := filepath.Join(candidateRoot, launcherName)
			if _, err := os.Stat(candidateLauncher); err == nil {
				return candidateRoot, nil
			}
		}
	}

	hostRoot, err := resolveHostRoot(cleanRoot)
	if err != nil {
		return "", err
	}
	return hostRoot, nil
}

func launchHost(hostRoot string) error {
	command := exec.Command("cmd", "/c", "start", "", launcherName)
	command.Dir = hostRoot
	return command.Run()
}

func resolveHostRoot(targetRoot string) (string, error) {
	directLauncher := filepath.Join(targetRoot, launcherName)
	if _, err := os.Stat(directLauncher); err == nil {
		return targetRoot, nil
	}

	entries, err := os.ReadDir(targetRoot)
	if err != nil {
		return "", err
	}

	var (
		selectedRoot string
		selectedMod  time.Time
	)
	for _, entry := range entries {
		if !entry.IsDir() {
			continue
		}
		candidateRoot := filepath.Join(targetRoot, entry.Name())
		candidateLauncher := filepath.Join(candidateRoot, launcherName)
		if _, err := os.Stat(candidateLauncher); err == nil {
			info, infoErr := entry.Info()
			modTime := time.Time{}
			if infoErr == nil {
				modTime = info.ModTime()
			}
			if selectedRoot == "" || modTime.After(selectedMod) || (modTime.Equal(selectedMod) && candidateRoot > selectedRoot) {
				selectedRoot = candidateRoot
				selectedMod = modTime
			}
		}
	}

	if selectedRoot != "" {
		return selectedRoot, nil
	}

	return "", os.ErrNotExist
}

func main() {
	fmt.Println(productName)
	fmt.Println("Preparing the Windows host package with the current server snapshot.")
	fmt.Println()

	targetRoot, err := targetRoot()
	if err != nil {
		waitForEnter(fmt.Sprintf("Could not resolve the installation directory: %v", err))
		os.Exit(1)
	}

	fmt.Printf("Extracting %s to:\n%s\n\n", payloadZipName, targetRoot)
	hostRoot, err := extractBundle(targetRoot)
	if err != nil {
		waitForEnter(fmt.Sprintf("Could not extract the host package: %v", err))
		os.Exit(1)
	}

	if err := launchHost(hostRoot); err != nil {
		waitForEnter(fmt.Sprintf("Could not start the Windows host launcher: %v", err))
		os.Exit(1)
	}

	fmt.Println("The host launcher was started successfully.")
}
