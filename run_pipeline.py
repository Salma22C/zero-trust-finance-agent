import asyncio
import os
import sys
from dotenv import load_dotenv
from zero_trust_pipeline import ZeroTrustFinancePipeline

# Load local environment variables (.env file)
load_dotenv()

# Default budget limits for category evaluation
BUDGET_LIMITS = {
    "Dining/Coffee": 50.0,
    "Groceries": 100.0,
    "Entertainment": 30.0
}

async def main():
    print("=== Zero-Trust Personal Finance Assistant ===")
    
    # 🛠️ Check if a filename was provided in the terminal command
    if len(sys.argv) < 2:
        print("\n❌ Error: Please specify a text file to process.")
        print("Usage: python run_pipeline.py <filename.txt>")
        print("Example: python run_pipeline.py june_extra_expenses.txt")
        return

    target_file = sys.argv[1]

    # 🛠️ Verify the file actually exists locally
    if not os.path.exists(target_file):
        print(f"\n❌ Error: The file '{target_file}' was not found in this directory.")
        return

    print(f"Reading target log file: {target_file}")
    with open(target_file, "r", encoding="utf-8") as f:
        log_content = f.read()

    print("Initializing Multi-Agent Pipeline...")
    pipeline = ZeroTrustFinancePipeline(budget_limits=BUDGET_LIMITS)
    
    print("\n--- Raw Input Log ---")
    print(log_content.strip())
    
    print("\nRunning Pipeline Nodes...")
    report = await pipeline.run(log_content)
    
    print("\n--- Final Executive Summary Report ---")
    print(report)
    
    # 🛠️ Dynamically names the output report based on your input file name
    base_name = os.path.splitext(target_file)[0]
    output_path = f"{base_name}_summary_report.md"
    
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"\nReport successfully saved to {output_path}")

if __name__ == "__main__":
    asyncio.run(main())