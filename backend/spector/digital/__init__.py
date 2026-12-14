"""Digital Presence Analyzer modules (Quick Scan, Deep Scan, Lighthouse, Accessibility, Tech)."""

from .accessibility import AccessibilityAuditor, AccessibilityReport, AccessibilityViolation
from .deep_scan import DeepScanner, DeepScanReport
from .lighthouse import LighthouseAdapter, LighthouseReport
from .quick_scan import QuickScanner, QuickScanReport, TechnicalIssue
from .technology_detection import detect_technologies
from .website_discovery import discover_and_quick_scan

__all__ = [
    "AccessibilityAuditor",
    "AccessibilityReport",
    "AccessibilityViolation",
    "DeepScanReport",
    "DeepScanner",
    "LighthouseAdapter",
    "LighthouseReport",
    "QuickScanReport",
    "QuickScanner",
    "TechnicalIssue",
    "detect_technologies",
    "discover_and_quick_scan",
]
