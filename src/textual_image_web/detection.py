"""Terminal capability detection for image rendering.

Detects which image rendering protocols are supported by the current terminal.
"""

import os
import subprocess
import sys
from dataclasses import dataclass
from typing import Optional


@dataclass
class TerminalCapabilities:
    """Detected terminal capabilities for image rendering."""
    
    terminal_type: str
    """The detected terminal type or program name."""
    
    supports_sixel: bool = False
    """Whether terminal supports Sixel graphics protocol."""
    
    supports_kitty: bool = False
    """Whether terminal supports Kitty graphics protocol."""
    
    supports_iterm2: bool = False
    """Whether terminal supports iTerm2 inline images."""
    
    is_web_mode: bool = False
    """Whether running in textual-web mode."""
    
    is_interactive: bool = True
    """Whether terminal is interactive (has TTY)."""
    
    @property
    def supports_graphics(self) -> bool:
        """Whether terminal supports any graphics protocol."""
        return self.supports_sixel or self.supports_kitty or self.supports_iterm2
    
    @property
    def best_protocol(self) -> Optional[str]:
        """Return the best available graphics protocol."""
        if self.supports_kitty:
            return "kitty"
        elif self.supports_sixel:
            return "sixel"
        elif self.supports_iterm2:
            return "iterm2"
        elif self.is_web_mode:
            return "web"
        else:
            return None


def _tmux_shows_sixel() -> bool:
    """True if this tmux was built with sixel support and the attached terminal has the sixel feature."""
    try:
        out = subprocess.run(["tmux", "display-message", "-p", "#{sixel_support} #{client_termfeatures}"],
                             capture_output=True, text=True, timeout=2).stdout.split(None, 1)
    except (OSError, subprocess.SubprocessError):
        return False
    return len(out) == 2 and out[0] == "1" and "sixel" in out[1].strip().split(",")


def detect_terminal_capabilities() -> TerminalCapabilities:
    """Detect current terminal capabilities for image rendering.
    
    Returns:
        TerminalCapabilities: Detected capabilities
        
    Example:
        >>> caps = detect_terminal_capabilities()
        >>> if caps.supports_graphics:
        ...     print(f"Graphics supported via {caps.best_protocol}")
        >>> else:
        ...     print("No graphics support, will use web fallback")
    """
    # Get environment variables
    term = os.environ.get("TERM", "").lower()
    term_program = os.environ.get("TERM_PROGRAM", "").lower()
    colorterm = os.environ.get("COLORTERM", "").lower()
    
    # Check if we're in a TTY
    is_interactive = sys.stdout.isatty() if hasattr(sys.stdout, "isatty") else False
    
    # Initialize capabilities
    caps = TerminalCapabilities(
        terminal_type=term_program or term or "unknown",
        is_interactive=is_interactive,
    )
    
    # Detect terminal type
    if term_program == "iterm.app":
        caps.supports_iterm2 = True
    elif term_program == "kitty":
        caps.supports_kitty = True
    elif term_program == "wezterm":
        caps.supports_iterm2 = True  # WezTerm supports iTerm2 protocol
    elif "xterm" in term:
        # Check for sixel support in xterm-like terminals
        if "sixel" in term or os.environ.get("TERM_FEATURES", "").find("sixel") != -1:
            caps.supports_sixel = True
    elif "mlterm" in term:
        caps.supports_sixel = True
    
    # tmux/byobu hides the outer terminal: ask tmux whether it passes sixel images on
    if os.environ.get("TMUX"):
        caps.supports_kitty = caps.supports_iterm2 = False
        caps.supports_sixel = _tmux_shows_sixel()
    elif term.startswith("foot"):
        caps.supports_sixel = True
    elif term == "xterm-kitty" or "ghostty" in (term + term_program):
        caps.supports_kitty = True

    # Environment variable overrides for testing
    if os.environ.get("FORCE_SIXEL") == "1":
        caps.supports_sixel = True
    if os.environ.get("FORCE_KITTY") == "1":
        caps.supports_kitty = True
    if os.environ.get("FORCE_ITERM2") == "1":
        caps.supports_iterm2 = True
    if os.environ.get("TEXTUAL_WEB_MODE") == "1":
        caps.is_web_mode = True
    
    return caps


def should_use_textual_image() -> bool:
    """Determine if we should use textual-image package.
    
    Returns:
        bool: True if terminal supports graphics and textual-image should be used
    """
    caps = detect_terminal_capabilities()
    return caps.supports_graphics and caps.is_interactive


def should_use_web_fallback() -> bool:
    """Determine if we should use web-based fallback rendering.
    
    Returns:
        bool: True if we should use web fallback (no graphics support or web mode)
    """
    caps = detect_terminal_capabilities()
    return caps.is_web_mode or not caps.supports_graphics
