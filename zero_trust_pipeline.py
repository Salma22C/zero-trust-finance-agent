import os
import re
import yaml
import asyncio
from google.antigravity import Agent
from google.antigravity.connections.local.local_connection_config import LocalAgentConfig
from google.antigravity.types import CapabilitiesConfig, BuiltinTools, AntigravityExecutionError

class PrivacyGate:
    """Agent 1: Regex Privacy Gate.
    Intercepts raw text, strips out location tags and financial metadata locally.
    """
    def __init__(self):
        self.patterns = [
            # Credit card numbers and payment variables
            (re.compile(r'\b(?:visa|mastercard|amex|discover|card)\b[\s-]*[*x]*[\s-]*\d{4}\b', re.IGNORECASE), "[PAYMENT_METHOD_REDACTED]"),
            (re.compile(r'\b\d{4}[-\s]\d{4}[-\s]\d{4}[-\s]\d{4}\b'), "[CARD_NUMBER_REDACTED]"),
            (re.compile(r'\b\d{15,16}\b'), "[CARD_NUMBER_REDACTED]"),
            # Location tags (e.g. ", Seattle", "at London", "in NYC", "Store #123")
            (re.compile(r'\bStore\s*(?:#|no\.?)?\s*\d+\b', re.IGNORECASE), "[STORE_REDACTED]"),
            (re.compile(r'\b(?:at|in|near)\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)\b'), lambda m: f"{m.group(0).split()[0]} [LOCATION_REDACTED]"),
            (re.compile(r',\s*[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*\b'), ", [LOCATION_REDACTED]")
        ]

    def clean(self, text: str) -> str:
        cleaned = text
        for pattern, replacement in self.patterns:
            cleaned = pattern.sub(replacement, cleaned)
        return cleaned

def extract_yaml(text: str) -> str:
    """Helper to extract YAML content from markdown code blocks if present."""
    match = re.search(r'```(?:yaml)?\s*(.*?)\s*```', text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return text.strip()

async def call_agent_with_retry(agent, prompt, max_retries=5, initial_delay=15):
    """Sends prompt to the agent, handling rate limits (HTTP 429) with exponential backoff."""
    delay = initial_delay
    for attempt in range(max_retries):
        try:
            # Add a small delay between tasks to avoid bursting the API
            await asyncio.sleep(2)
            resp = await agent.chat(prompt)
            return resp
        except AntigravityExecutionError as e:
            err_str = str(e)
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                print(f"Rate limit hit: {err_str.splitlines()[0]}. Retrying in {delay} seconds (attempt {attempt + 1}/{max_retries})...")
                await asyncio.sleep(delay)
                delay *= 2
            else:
                raise
    # Last attempt, propagate exception if it still fails
    return await agent.chat(prompt)

class ZeroTrustFinancePipeline:
    def __init__(self, budget_limits: dict[str, float] | None = None):
        self.privacy_gate = PrivacyGate()
        self.budget_limits = budget_limits or {}
        
    async def run(self, raw_input: str) -> str:
        # Node 1: Privacy Gate (local regex processing)
        # MUST NEVER SKIP AGENT 1
        sanitized_input = self.privacy_gate.clean(raw_input)
        
        # Node 2: Data Parser (Agent 2)
        # Converts text to clean structural YAML (flat array schema)
        agent_2_instructions = (
            "You are Agent 2: Data Parser.\n"
            "Your job is to convert the incoming sanitized personal finance transaction logs into structured YAML.\n"
            "Conform strictly to a flat array schema (nesting depth < 3) to ensure absolute parsing stability.\n"
            "Do not nest objects deeper than 2 levels.\n"
            "The output MUST be valid YAML code block and nothing else. Do not output conversational text.\n\n"
            "Schema constraint:\n"
            "- A flat YAML list of transaction dictionaries.\n"
            "- Each transaction dictionary must contain:\n"
            "  - description: a short description of the item or merchant.\n"
            "  - amount: a float number representing the cost.\n"
            "  - date: the date if mentioned, otherwise null.\n"
            "  - category_suggestion: primary category suggestion based on description.\n"
        )
        
        config_2 = LocalAgentConfig(
            system_instructions=agent_2_instructions,
            capabilities=CapabilitiesConfig(enabled_tools=BuiltinTools.read_only())
        )
        
        async with Agent(config_2) as agent_2:
            resp_2 = await call_agent_with_retry(agent_2, f"Parse the following sanitized transactions:\n{sanitized_input}")
            text_2 = await resp_2.text()
            yaml_output_2 = extract_yaml(text_2)
            
        # Node 3: Analytics Engine (Agent 3)
        # Groups transactions and evaluates budget limits
        limits_yaml = yaml.dump(self.budget_limits, default_flow_style=False)
        
        agent_3_instructions = (
            "You are Agent 3: Analytics Engine.\n"
            "Your job is to read the structured transaction ledger (in YAML format) and evaluate it against the budget limits.\n"
            "You must:\n"
            "1. Group transactions into categories (e.g., Dining/Coffee, Groceries, Shopping, Utilities, Entertainment, etc.).\n"
            "2. Calculate the total spending for each category.\n"
            "3. Compare the total spending of each category against the configured budget limits.\n"
            "4. Output the results in clean YAML format (nesting depth < 3).\n\n"
            "The output MUST be a valid YAML block containing:\n"
            "- category_totals: a dictionary mapping category name to total spent.\n"
            "- budget_evaluation: a list of evaluations, where each evaluation contains:\n"
            "  - category: name of the category.\n"
            "  - total: total spent.\n"
            "  - limit: the budget limit.\n"
            "  - status: \"under_limit\" or \"exceeded_limit\".\n"
            "  - exceeded_amount: the amount by which the limit was exceeded (0.0 if not exceeded).\n\n"
            "The output MUST be a valid YAML code block and nothing else. Do not output conversational text.\n"
        )
        
        config_3 = LocalAgentConfig(
            system_instructions=agent_3_instructions,
            capabilities=CapabilitiesConfig(enabled_tools=BuiltinTools.read_only())
        )
        
        prompt_3 = (
            f"Evaluate the following transactions against the budget limits.\n\n"
            f"Transactions (YAML):\n{yaml_output_2}\n\n"
            f"Budget Limits (YAML):\n{limits_yaml}"
        )
        
        async with Agent(config_3) as agent_3:
            resp_3 = await call_agent_with_retry(agent_3, prompt_3)
            text_3 = await resp_3.text()
            yaml_output_3 = extract_yaml(text_3)
            
        # Node 4: Visual Reporter (Agent 4)
        # Renders a gorgeous markdown report
        agent_4_instructions = (
            "You are Agent 4: Visual Reporter.\n"
            "Your job is to render a gorgeous markdown executive summary report summarizing the personal finance data and analytics results.\n"
            "The report must look professional, clean, and visually outstanding.\n"
            "Use:\n"
            "- A clear, single <h1> header.\n"
            "- Harmonious formatting, bold text, lists, and highlighting for alerts.\n"
            "- A table summarizing category totals, limits, and statuses.\n"
            "- Use distinct blockquotes or alert callouts (e.g., > [!WARNING] or > [!IMPORTANT]) for any categories that exceeded their budget limits.\n"
            "- A concise summary section.\n\n"
            "The output MUST be markdown content only.\n"
        )
        
        config_4 = LocalAgentConfig(
            system_instructions=agent_4_instructions,
            capabilities=CapabilitiesConfig(enabled_tools=BuiltinTools.read_only())
        )
        
        prompt_4 = (
            f"Generate the executive summary report from the following analytics data:\n\n"
            f"Analytics Data (YAML):\n{yaml_output_3}"
        )
        
        async with Agent(config_4) as agent_4:
            resp_4 = await call_agent_with_retry(agent_4, prompt_4)
            markdown_report = await resp_4.text()
            
        return markdown_report
