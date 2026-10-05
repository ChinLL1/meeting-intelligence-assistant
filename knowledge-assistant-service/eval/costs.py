"""What an evaluation run cost, from the tokens it used.

Prices are US dollars per million tokens (input, output), read off OpenAI's pricing page
on 2026-10-05. They change: check the page before trusting an old estimate.
"""

PRICES = {
    "gpt-5.5": (5.00, 30.00),
    "gpt-5.4": (2.50, 15.00),
    "gpt-5.4-mini": (0.75, 4.50),
    "gpt-5.4-nano": (0.20, 1.25),
    "text-embedding-3-large": (0.13, 0.0),
    "text-embedding-3-small": (0.02, 0.0),
}


def dollars(model: str, input_tokens: int, output_tokens: int) -> float:
    """Cost of the given tokens; 0.0 for a model with no listed price (Gemini, local)."""
    price_in, price_out = PRICES.get(model, (0.0, 0.0))
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000
