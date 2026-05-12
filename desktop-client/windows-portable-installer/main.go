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
	productName   = "Produktionsliste Windows Launcher"
	targetDirName = "ProduktionslistePortable"
	launcherName  = "Produktionsliste.exe"
)

//go:embed payload/produktionsliste-win-unpacked.zip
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

func resolveAppRoot(targetRoot string) (string, error) {
	directLauncher := filepath.Join(targetRoot, launcherName)
	if _, err := os.Stat(directLauncher); err == nil {
		return targetRoot, nil
	}

	entries, err := os.ReadDir(targetRoot)
	if err != nil {
		return "", err
	}

	for _, entry := range entries {
		if !entry.IsDir() {
			continue
		}
		candidateRoot := filepath.Join(targetRoot, entry.Name())
		candidateLauncher := filepath.Join(candidateRoot, launcherName)
		if _, err := os.Stat(candidateLauncher); err == nil {
			return candidateRoot, nil
		}
	}

	return "", os.ErrNotExist
}

func launchApp(targetRoot string) error {
	appRoot, err := resolveAppRoot(targetRoot)
	if err != nil {
		return err
	}

	command := exec.Command("cmd", "/c", "start", "", launcherName)
	command.Dir = appRoot
	return command.Run()
}

func main() {
	fmt.Println(productName)
	fmt.Println("Preparing the packaged Windows app.")
	fmt.Println()

	targetRoot, err := targetRoot()
	if err != nil {
		waitForEnter(fmt.Sprintf("Could not resolve the installation directory: %v", err))
		os.Exit(1)
	}

	fmt.Printf("Extracting to:\n%s\n\n", targetRoot)
	if err := extractBundle(targetRoot); err != nil {
		waitForEnter(fmt.Sprintf("Could not extract the Windows app: %v", err))
		os.Exit(1)
	}

	if err := launchApp(targetRoot); err != nil {
		waitForEnter(fmt.Sprintf("Could not start the Windows app: %v", err))
		os.Exit(1)
	}

	fmt.Println("The Windows app was started successfully.")
}
