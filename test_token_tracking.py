"""
Demo script to test token tracking functionality
"""

import asyncio
from utils.token_tracker import get_tracker, record_usage


async def demo_token_tracking():
    """Demonstrate token tracking features"""
    print("=" * 80)
    print("TOKEN TRACKING DEMO")
    print("=" * 80)
    
    # Get tracker instance
    tracker = get_tracker()
    tracker.reset()  # Start fresh
    
    print("\n1. Recording simulated API calls...")
    
    # Simulate some API calls
    record_usage(
        model_name="gemini-3.1-pro-preview",
        provider="gemini",
        agent_name="planner",
        input_tokens=2500,
        output_tokens=1000,
        duration_ms=3500.0
    )
    
    record_usage(
        model_name="gemini-3.1-flash-image-preview",
        provider="gemini",
        agent_name="visualizer",
        input_tokens=3000,
        output_tokens=500,
        duration_ms=8200.0
    )
    
    record_usage(
        model_name="gemini-3.1-pro-preview",
        provider="gemini",
        agent_name="critic",
        input_tokens=1500,
        output_tokens=800,
        duration_ms=2800.0
    )
    
    record_usage(
        model_name="gemini-3.1-flash-image-preview",
        provider="gemini",
        agent_name="visualizer",
        input_tokens=2800,
        output_tokens=450,
        duration_ms=7600.0
    )
    
    record_usage(
        model_name="gemini-3.1-pro-preview",
        provider="gemini",
        agent_name="stylist",
        input_tokens=1200,
        output_tokens=600,
        duration_ms=2200.0
    )
    
    # Simulate an error
    record_usage(
        model_name="gemini-3.1-pro-preview",
        provider="gemini",
        agent_name="planner",
        duration_ms=1500.0,
        error=True,
        error_message="503 Service Unavailable"
    )
    
    print("✅ Recorded 6 API calls (5 successful, 1 failed)")
    
    # Get and display stats
    print("\n2. Getting statistics...")
    stats = tracker.get_stats()
    
    print(f"\nBasic Stats:")
    print(f"  Total Calls: {stats.total_calls}")
    print(f"  Failed Calls: {stats.failed_calls}")
    print(f"  Total Input Tokens: {stats.total_input_tokens:,}")
    print(f"  Total Output Tokens: {stats.total_output_tokens:,}")
    print(f"  Total Tokens: {stats.total_tokens:,}")
    print(f"  Estimated Cost: ${stats.total_cost_usd:.4f}")
    
    print("\nBy Agent:")
    for agent, data in sorted(stats.by_agent.items()):
        print(f"  {agent}: {data['calls']} calls, {data['total']:,} tokens, ${data['cost']:.4f}")
    
    print("\nBy Model:")
    for model, data in sorted(stats.by_model.items()):
        print(f"  {model}:")
        print(f"    {data['calls']} calls, In: {data['input']:,}, Out: {data['output']:,}, ${data['cost']:.4f}")
    
    # Print full summary
    print("\n3. Full summary:")
    tracker.print_summary()
    
    # Save to file
    print("\n4. Saving to file...")
    from pathlib import Path
    output_file = Path("results/demo/test_token_usage.json")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    tracker.save_to_file(output_file)
    print(f"✅ Saved to: {output_file}")
    
    # Test enable/disable
    print("\n5. Testing enable/disable...")
    print(f"Currently enabled: {tracker.is_enabled()}")
    
    tracker.disable()
    print(f"After disable: {tracker.is_enabled()}")
    
    # This should not be recorded
    record_usage(
        model_name="gemini-3.1-pro-preview",
        provider="gemini",
        agent_name="test",
        input_tokens=1000,
        output_tokens=500
    )
    
    stats_after_disable = tracker.get_stats()
    print(f"Calls after recording while disabled: {stats_after_disable.total_calls} (should still be {stats.total_calls})")
    
    tracker.enable()
    print(f"After enable: {tracker.is_enabled()}")
    
    print("\n" + "=" * 80)
    print("DEMO COMPLETED SUCCESSFULLY!")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(demo_token_tracking())
