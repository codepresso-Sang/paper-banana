# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
Token usage tracking utility for monitoring API calls and costs.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime
import json
from pathlib import Path
import threading


@dataclass
class TokenUsage:
    """Record of token usage for a single API call"""
    timestamp: str
    model_name: str
    provider: str  # gemini, openai, anthropic, openrouter
    agent_name: str  # retriever, planner, stylist, visualizer, critic, etc.
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    duration_ms: float = 0.0  # API call duration in milliseconds
    error: bool = False
    error_message: str = ""
    image_count: int = 0  # number of images generated (for image-pricing models)


@dataclass
class TokenStats:
    """Aggregated statistics for token usage"""
    total_calls: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    total_duration_ms: float = 0.0
    avg_duration_ms: float = 0.0
    failed_calls: int = 0
    by_model: Dict[str, Dict[str, int]] = field(default_factory=dict)
    by_agent: Dict[str, Dict[str, int]] = field(default_factory=dict)
    by_provider: Dict[str, Dict[str, int]] = field(default_factory=dict)


class TokenTracker:
    """Global token usage tracker with thread-safe operations"""
    
    # Approximate pricing per 1M tokens (USD) - update as needed
    # Source: Provider pricing pages as of 2026
    PRICING = {
        "gemini-3.1-pro-preview": {"input": 1.25, "output": 5.0},
        "gemini-3.1-flash-preview": {"input": 0.15, "output": 0.6},
        "gemini-3.1-flash-image-preview": {"input": 0.15, "output": 0.6},
        "gemini-3-pro-preview": {"input": 1.0, "output": 4.0},
        "gemini-3-pro-image-preview": {"input": 1.0, "output": 4.0},
        "gpt-4o": {"input": 2.5, "output": 10.0},
        "gpt-4o-mini": {"input": 0.15, "output": 0.6},
        "gpt-image-3-high": {"input": 0.04, "output": 0.04},  # per image, not tokens
        # TODO verify gpt-image-2 pricing — placeholder values
        "gpt-image-2": {"low": 0.011, "medium": 0.042, "high": 0.167},
        "openrouter/openai/gpt-image-2": {"low": 0.011, "medium": 0.042, "high": 0.167},
        "claude-3-5-sonnet-20241022": {"input": 3.0, "output": 15.0},
        "claude-3-opus": {"input": 15.0, "output": 75.0},
        "claude-3-haiku": {"input": 0.25, "output": 1.25},
        # OpenRouter uses pass-through pricing, these are estimates
        "openrouter/google/gemini-3.1-pro-preview": {"input": 1.25, "output": 5.0},
        "openrouter/anthropic/claude-3-5-sonnet-20241022": {"input": 3.0, "output": 15.0},
    }
    
    def __init__(self):
        self.usage_records: List[TokenUsage] = []
        self._lock = threading.Lock()
        self._enabled = True
        
    def enable(self):
        """Enable token tracking"""
        self._enabled = True
        
    def disable(self):
        """Disable token tracking"""
        self._enabled = False
        
    def is_enabled(self) -> bool:
        """Check if tracking is enabled"""
        return self._enabled
    
    def _estimate_cost(
        self,
        model_name: str,
        input_tokens: int,
        output_tokens: int,
        image_count: int = 0,
        quality: str = "high",
    ) -> float:
        """Estimate cost based on token usage and pricing.

        For image-pricing models (pricing dict has low/medium/high keys),
        cost is calculated as image_count * tier_price.
        For token-based models, cost is calculated per million tokens.
        """
        pricing = self.PRICING.get(model_name)
        if not pricing:
            # Try to find approximate pricing for similar models
            for key, price in self.PRICING.items():
                if key.split("/")[-1] in model_name or model_name in key:
                    pricing = price
                    break

        if not pricing:
            return 0.0

        # Image-tier pricing: dict has low/medium/high keys instead of input/output
        if "low" in pricing and "medium" in pricing and "high" in pricing:
            tier = quality if quality in pricing else "high"
            return image_count * pricing[tier]

        # Token-based pricing: cost per million tokens
        input_cost = (input_tokens / 1_000_000) * pricing["input"]
        output_cost = (output_tokens / 1_000_000) * pricing["output"]
        return input_cost + output_cost
    
    def record(
        self,
        model_name: str,
        provider: str,
        agent_name: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        total_tokens: Optional[int] = None,
        duration_ms: float = 0.0,
        error: bool = False,
        error_message: str = "",
        image_count: Optional[int] = None,
        quality: str = "high",
        cost_override: Optional[float] = None,
    ):
        """Record a single API call's token usage.

        New optional params (backward-compatible):
        - image_count: number of images generated; used for image-tier cost models
        - quality: image quality tier ("low", "medium", "high"); used with image_count
        - cost_override: if set, bypasses all cost estimation and uses this value directly
        """
        if not self._enabled:
            return

        with self._lock:
            if total_tokens is None:
                total_tokens = input_tokens + output_tokens

            img_count = image_count if image_count is not None else 0

            if cost_override is not None:
                cost = cost_override
            else:
                cost = self._estimate_cost(
                    model_name, input_tokens, output_tokens,
                    image_count=img_count, quality=quality
                )

            usage = TokenUsage(
                timestamp=datetime.now().isoformat(),
                model_name=model_name,
                provider=provider,
                agent_name=agent_name,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                cost_usd=cost,
                duration_ms=duration_ms,
                error=error,
                error_message=error_message,
                image_count=img_count,
            )

            self.usage_records.append(usage)
    
    def get_stats(self) -> TokenStats:
        """Get aggregated statistics"""
        with self._lock:
            stats = TokenStats()
            
            for record in self.usage_records:
                stats.total_calls += 1
                stats.total_input_tokens += record.input_tokens
                stats.total_output_tokens += record.output_tokens
                stats.total_tokens += record.total_tokens
                stats.total_cost_usd += record.cost_usd
                stats.total_duration_ms += record.duration_ms
                
                if record.error:
                    stats.failed_calls += 1
                
                # By model
                if record.model_name not in stats.by_model:
                    stats.by_model[record.model_name] = {
                        "calls": 0, "input": 0, "output": 0, "total": 0, "cost": 0.0, "duration_ms": 0.0
                    }
                stats.by_model[record.model_name]["calls"] += 1
                stats.by_model[record.model_name]["input"] += record.input_tokens
                stats.by_model[record.model_name]["output"] += record.output_tokens
                stats.by_model[record.model_name]["total"] += record.total_tokens
                stats.by_model[record.model_name]["cost"] += record.cost_usd
                stats.by_model[record.model_name]["duration_ms"] += record.duration_ms
                
                # By agent
                if record.agent_name not in stats.by_agent:
                    stats.by_agent[record.agent_name] = {
                        "calls": 0, "input": 0, "output": 0, "total": 0, "cost": 0.0, "duration_ms": 0.0
                    }
                stats.by_agent[record.agent_name]["calls"] += 1
                stats.by_agent[record.agent_name]["input"] += record.input_tokens
                stats.by_agent[record.agent_name]["output"] += record.output_tokens
                stats.by_agent[record.agent_name]["total"] += record.total_tokens
                stats.by_agent[record.agent_name]["cost"] += record.cost_usd
                stats.by_agent[record.agent_name]["duration_ms"] += record.duration_ms
                
                # By provider
                if record.provider not in stats.by_provider:
                    stats.by_provider[record.provider] = {
                        "calls": 0, "input": 0, "output": 0, "total": 0, "cost": 0.0, "duration_ms": 0.0
                    }
                stats.by_provider[record.provider]["calls"] += 1
                stats.by_provider[record.provider]["input"] += record.input_tokens
                stats.by_provider[record.provider]["output"] += record.output_tokens
                stats.by_provider[record.provider]["total"] += record.total_tokens
                stats.by_provider[record.provider]["cost"] += record.cost_usd
                stats.by_provider[record.provider]["duration_ms"] += record.duration_ms
            
            # Calculate average duration
            if stats.total_calls > 0:
                stats.avg_duration_ms = stats.total_duration_ms / stats.total_calls
            
            return stats
    
    def print_summary(self):
        """Print a formatted summary of token usage"""
        stats = self.get_stats()
        
        print("\n" + "="*80)
        print("TOKEN USAGE SUMMARY")
        print("="*80)
        
        print(f"\n📊 Overall Statistics:")
        print(f"  Total API Calls: {stats.total_calls}")
        print(f"  Failed Calls: {stats.failed_calls}")
        print(f"  Input Tokens: {stats.total_input_tokens:,}")
        print(f"  Output Tokens: {stats.total_output_tokens:,}")
        print(f"  Total Tokens: {stats.total_tokens:,}")
        print(f"  Estimated Cost: ${stats.total_cost_usd:.4f}")
        print(f"  Total Duration: {stats.total_duration_ms / 1000:.2f}s")
        print(f"  Avg Duration: {stats.avg_duration_ms / 1000:.2f}s per call")
        
        if stats.by_provider:
            print(f"\n🔌 By Provider:")
            for provider, data in sorted(stats.by_provider.items()):
                print(f"  {provider}:")
                avg_time = data['duration_ms'] / data['calls'] if data['calls'] > 0 else 0
                print(f"    Calls: {data['calls']}, Tokens: {data['total']:,}, Cost: ${data['cost']:.4f}, Avg: {avg_time / 1000:.2f}s")
        
        if stats.by_agent:
            print(f"\n🤖 By Agent:")
            for agent, data in sorted(stats.by_agent.items()):
                print(f"  {agent}:")
                avg_time = data['duration_ms'] / data['calls'] if data['calls'] > 0 else 0
                print(f"    Calls: {data['calls']}, Tokens: {data['total']:,}, Cost: ${data['cost']:.4f}, Avg: {avg_time / 1000:.2f}s")
        
        if stats.by_model:
            print(f"\n🔧 By Model:")
            for model, data in sorted(stats.by_model.items()):
                print(f"  {model}:")
                avg_time = data['duration_ms'] / data['calls'] if data['calls'] > 0 else 0
                print(f"    Calls: {data['calls']}, In: {data['input']:,}, Out: {data['output']:,}, Cost: ${data['cost']:.4f}, Avg: {avg_time / 1000:.2f}s")
        
        print("="*80 + "\n")
    
    def save_to_file(self, filepath: Path):
        """Save detailed usage records to a JSON file"""
        with self._lock:
            data = {
                "summary": {
                    "total_calls": len(self.usage_records),
                    "total_tokens": sum(r.total_tokens for r in self.usage_records),
                    "total_cost_usd": sum(r.cost_usd for r in self.usage_records),
                    "total_duration_ms": sum(r.duration_ms for r in self.usage_records),
                    "avg_duration_ms": sum(r.duration_ms for r in self.usage_records) / len(self.usage_records) if self.usage_records else 0,
                },
                "records": [
                    {
                        "timestamp": r.timestamp,
                        "model_name": r.model_name,
                        "provider": r.provider,
                        "agent_name": r.agent_name,
                        "input_tokens": r.input_tokens,
                        "output_tokens": r.output_tokens,
                        "total_tokens": r.total_tokens,
                        "cost_usd": r.cost_usd,
                        "duration_ms": r.duration_ms,
                        "duration_s": r.duration_ms / 1000,
                        "error": r.error,
                        "error_message": r.error_message,
                    }
                    for r in self.usage_records
                ]
            }
            
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
    
    def reset(self):
        """Clear all recorded usage"""
        with self._lock:
            self.usage_records.clear()


# Global singleton instance
_global_tracker = TokenTracker()


def get_tracker() -> TokenTracker:
    """Get the global token tracker instance"""
    return _global_tracker


def record_usage(
    model_name: str,
    provider: str,
    agent_name: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    total_tokens: Optional[int] = None,
    duration_ms: float = 0.0,
    error: bool = False,
    error_message: str = "",
    image_count: Optional[int] = None,
    quality: str = "high",
    cost_override: Optional[float] = None,
):
    """Convenience function to record usage on global tracker.

    New optional params (backward-compatible):
    - image_count: number of images generated; used for image-tier cost models
    - quality: image quality tier ("low", "medium", "high"); used with image_count
    - cost_override: if set, bypasses all cost estimation and uses this value directly
    """
    _global_tracker.record(
        model_name=model_name,
        provider=provider,
        agent_name=agent_name,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        duration_ms=duration_ms,
        error=error,
        error_message=error_message,
        image_count=image_count,
        quality=quality,
        cost_override=cost_override,
    )
