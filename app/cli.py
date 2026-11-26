"""
Command-Line Interface (CLI) for TikTok Downloader.
Provides both an interactive rich menu and flag-based arguments for automation.
"""

import os
import sys
import argparse
from typing import Optional
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.prompt import Prompt, IntPrompt, Confirm
from rich.progress import (
    Progress,
    SpinnerColumn,
    TextColumn,
    BarColumn,
    DownloadColumn,
    TransferSpeedColumn,
    TimeRemainingColumn,
)

from app.downloader import (
    TikTokDownloader,
    normalize_account_input,
    is_video_url,
    get_ffmpeg_executable,
)

console = Console()


def display_banner():
    """Displays a stylized banner for the application."""
    banner_text = (
        "[bold cyan]TikTok Video & Account Downloader[/bold cyan]\n"
        "[dim]Download individual videos or complete user profiles with ease[/dim]"
    )
    console.print(Panel(banner_text, style="bold blue", expand=False))


def create_progress_tracker():
    """Creates a Rich Progress bar instance and a handler hook."""
    progress = Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(),
        DownloadColumn(),
        TransferSpeedColumn(),
        TimeRemainingColumn(),
        transient=False,
    )
    
    task_id = None

    def progress_callback(status: dict):
        nonlocal task_id
        current_status = status.get("status")

        if current_status == "downloading":
            total = status.get("total_bytes") or 0
            downloaded = status.get("downloaded_bytes") or 0
            filename = os.path.basename(status.get("filename", "video.mp4"))

            if task_id is None:
                task_id = progress.add_task(f"[green]Downloading: {filename[:30]}", total=total)
            else:
                progress.update(task_id, completed=downloaded, total=total)

        elif current_status == "finished":
            if task_id is not None:
                progress.update(task_id, description="[bold green]Download complete!", completed=100)
                task_id = None

    return progress, progress_callback


def logger_callback(message: str, level: str = "info"):
    """Format and print log messages."""
    if level == "error":
        console.print(f"[bold red]✖ {message}[/bold red]")
    elif level == "warning":
        console.print(f"[bold yellow]⚠ {message}[/bold yellow]")
    elif level == "info":
        console.print(f"[dim cyan]ℹ[/dim cyan] {message}")


def open_folder_in_explorer(path: str):
    """Opens the destination folder in Windows Explorer."""
    abs_path = os.path.abspath(path)
    os.makedirs(abs_path, exist_ok=True)
    try:
        os.startfile(abs_path)
        console.print(f"[green]Opened folder: {abs_path}[/green]")
    except Exception as e:
        console.print(f"[red]Could not open folder: {e}[/red]")


def run_interactive_menu(downloader: TikTokDownloader):
    """Interactive loop for navigating download features."""
    while True:
        display_banner()

        table = Table(title="Select an Action", box=None)
        table.add_column("Option", style="bold cyan", justify="right")
        table.add_column("Description", style="white")

        table.add_row("1", "Download a Single TikTok Video")
        table.add_row("2", "Download a Complete TikTok Account / Profile")
        table.add_row("3", "Batch Download from Text File")
        table.add_row("4", "Open Downloads Folder")
        table.add_row("5", "Launch Graphical Desktop UI")
        table.add_row("6", "Exit")

        console.print(table)
        console.print()

        choice = Prompt.ask("Enter your choice", choices=["1", "2", "3", "4", "5", "6"], default="1")

        if choice == "1":
            console.print("\n[bold cyan]--- Download Single Video ---[/bold cyan]")
            url = Prompt.ask("Enter TikTok video URL (e.g., https://vm.tiktok.com/... or https://www.tiktok.com/@user/video/...)").strip()
            if not url:
                console.print("[yellow]No URL provided.[/yellow]\n")
                continue

            audio_only = Confirm.ask("Download audio only (MP3)?", default=False)
            save_metadata = Confirm.ask("Save metadata info (.json)?", default=False)

            console.print(f"\n[green]Fetching and downloading...[/green]")
            success = downloader.download_single(
                url=url,
                audio_only=audio_only,
                save_metadata=save_metadata,
            )
            if success:
                console.print("[bold green]✔ Single video downloaded successfully![/bold green]\n")
            else:
                console.print("[bold red]✖ Failed to download video. Please check the URL or network.[/bold red]\n")

        elif choice == "2":
            console.print("\n[bold cyan]--- Download TikTok Account ---[/bold cyan]")
            account = Prompt.ask("Enter TikTok username (e.g., @charlidamelio) or profile URL").strip()
            if not account:
                console.print("[yellow]No account provided.[/yellow]\n")
                continue

            download_all = Confirm.ask("Download ALL videos from this account?", default=True)
            max_videos = None
            if not download_all:
                max_videos = IntPrompt.ask("How many recent videos would you like to download?", default=10)

            audio_only = Confirm.ask("Download audio only (MP3)?", default=False)
            save_metadata = Confirm.ask("Save metadata info (.json)?", default=False)

            console.print(f"\n[green]Starting account backup for {account}...[/green]")
            success = downloader.download_account(
                account_input=account,
                max_videos=max_videos,
                audio_only=audio_only,
                save_metadata=save_metadata,
            )
            if success:
                console.print("[bold green]✔ Account download completed![/bold green]\n")
            else:
                console.print("[bold red]✖ Completed with some errors or no videos found.[/bold red]\n")

        elif choice == "3":
            console.print("\n[bold cyan]--- Batch Download from File ---[/bold cyan]")
            file_path = Prompt.ask("Enter path to text file containing URLs").strip()
            if not os.path.exists(file_path):
                console.print(f"[bold red]File not found: {file_path}[/bold red]\n")
                continue

            with open(file_path, "r", encoding="utf-8") as f:
                urls = [line.strip() for line in f if line.strip() and not line.startswith("#")]

            console.print(f"[cyan]Found {len(urls)} URLs to process.[/cyan]")
            audio_only = Confirm.ask("Download audio only (MP3)?", default=False)

            downloader.download_batch(urls=urls, audio_only=audio_only)
            console.print("[bold green]✔ Batch processing completed![/bold green]\n")

        elif choice == "4":
            open_folder_in_explorer(downloader.base_output_dir)

        elif choice == "5":
            from app.gui import launch_gui
            console.print("[cyan]Launching Desktop GUI...[/cyan]")
            launch_gui()

        elif choice == "6":
            console.print("[yellow]Goodbye![/yellow]")
            sys.exit(0)

        Prompt.ask("\nPress Enter to return to main menu...")
        console.clear()


def parse_cli_args() -> argparse.Namespace:
    """Configures command-line argument flags."""
    parser = argparse.ArgumentParser(
        description="TikTok Video and Account Downloader",
        formatter_class=argparse.RawTextHelpFormatter,
    )

    parser.add_argument(
        "-v", "--video",
        type=str,
        help="Download an individual TikTok video by URL.",
    )
    parser.add_argument(
        "-a", "--account",
        type=str,
        help="Download all or recent videos from an account (@username or profile URL).",
    )
    parser.add_argument(
        "-n", "--max",
        type=int,
        default=None,
        help="Maximum number of videos to download when archiving an account.",
    )
    parser.add_argument(
        "-b", "--batch",
        type=str,
        help="Path to a text file containing TikTok URLs (one per line).",
    )
    parser.add_argument(
        "-o", "--output",
        type=str,
        default="downloads",
        help="Directory to save downloaded files (default: 'downloads').",
    )
    parser.add_argument(
        "--audio",
        action="store_true",
        help="Extract audio only (MP3 format).",
    )
    parser.add_argument(
        "--metadata",
        action="store_true",
        help="Save video metadata (.json) alongside downloads.",
    )
    parser.add_argument(
        "--thumbnail",
        action="store_true",
        help="Save video thumbnail/cover images.",
    )
    parser.add_argument(
        "--no-archive",
        action="store_true",
        help="Do not maintain an archive log to skip previously downloaded videos.",
    )
    parser.add_argument(
        "-g", "--gui",
        action="store_true",
        help="Launch the desktop graphical interface (GUI).",
    )
    parser.add_argument(
        "-p", "--proxy",
        type=str,
        default=None,
        help="Proxy URL (e.g. http://127.0.0.1:1080 or socks5://127.0.0.1:10808).",
    )
    parser.add_argument(
        "-i", "--interactive",
        action="store_true",
        help="Launch the interactive terminal menu.",
    )

    return parser.parse_args()


def main():
    """Main CLI entry point."""
    args = parse_cli_args()

    # If GUI flag is passed, launch GUI
    if args.gui:
        from app.gui import launch_gui
        launch_gui()
        return

    progress, progress_cb = create_progress_tracker()

    downloader = TikTokDownloader(
        base_output_dir=args.output,
        progress_callback=progress_cb,
        log_callback=logger_callback,
        proxy=args.proxy,
    )

    # Check if any specific action flag was provided
    has_action = bool(args.video or args.account or args.batch)

    if not has_action or args.interactive:
        # Launch rich interactive menu
        run_interactive_menu(downloader)
        return

    # Direct command-line mode
    display_banner()
    with progress:
        if args.video:
            console.print(f"[bold cyan]Downloading individual video:[/bold cyan] {args.video}")
            success = downloader.download_single(
                url=args.video,
                output_dir=args.output,
                audio_only=args.audio,
                save_metadata=args.metadata,
                save_thumbnail=args.thumbnail,
            )
            if success:
                console.print("[bold green]✔ Download finished![/bold green]")
            else:
                console.print("[bold red]✖ Download failed.[/bold red]")

        elif args.account:
            console.print(f"[bold cyan]Downloading account:[/bold cyan] {args.account}")
            success = downloader.download_account(
                account_input=args.account,
                output_dir=args.output,
                max_videos=args.max,
                audio_only=args.audio,
                save_metadata=args.metadata,
                save_thumbnail=args.thumbnail,
                use_archive=not args.no_archive,
            )
            if success:
                console.print("[bold green]✔ Account download completed![/bold green]")
            else:
                console.print("[bold yellow]⚠ Completed with some issues or no videos.[/bold yellow]")

        elif args.batch:
            if not os.path.exists(args.batch):
                console.print(f"[bold red]Batch file not found: {args.batch}[/bold red]")
                sys.exit(1)
            with open(args.batch, "r", encoding="utf-8") as f:
                urls = [l.strip() for l in f if l.strip() and not l.startswith("#")]
            console.print(f"[bold cyan]Processing {len(urls)} URLs from file...[/bold cyan]")
            downloader.download_batch(
                urls=urls,
                output_dir=args.output,
                audio_only=args.audio,
                save_metadata=args.metadata,
                save_thumbnail=args.thumbnail,
            )
            console.print("[bold green]✔ Batch download finished![/bold green]")


if __name__ == "__main__":
    main()
