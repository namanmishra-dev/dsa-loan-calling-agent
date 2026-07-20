#!/usr/bin/env python3
"""Dial every contact in data/contacts.csv."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.campaign import run_campaign  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Run outbound loan calling campaign")
    parser.add_argument("--limit", type=int, default=None, help="Max number of calls")
    parser.add_argument("--dry-run", action="store_true", help="Print contacts without calling")
    parser.add_argument("--summary", action="store_true", help="Print a summary of campaign outcomes and exit")
    args = parser.parse_args()
    
    if args.summary:
        from app.results import get_campaign_summary
        summary = get_campaign_summary()
        print("=" * 45)
        print("          OUTBOUND CAMPAIGN SUMMARY          ")
        print("=" * 45)
        print(f"Total Dials Logged:    {summary['total_calls_logged']}")
        print(f"Completed Calls:        {summary['completed']}")
        print(f"Busy Leads:            {summary['busy']}")
        print(f"No Answer Leads:        {summary['no_answer']}")
        print(f"Failed Dials:           {summary['failed']}")
        print("-" * 45)
        print("Customer Interest Breakdown:")
        print(f"  Ready to Apply:       {summary['ready_to_apply']}")
        print(f"  Not Interested:       {summary['not_interested']}")
        print(f"  Declined after Rates: {summary['declined_after_rates']}")
        print(f"  Hung Up Mid-Call:     {summary['hung_up_mid_call']}")
        print("-" * 45)
        print(f"WhatsApp Checklist Sent:{summary['document_sms_sent']}")
        print("=" * 45)
        return
        
    run_campaign(limit=args.limit, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
