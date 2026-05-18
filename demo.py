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
Parallel Streamlit Demo for PaperBanana
Accepts user text input, duplicates it 10 times, and runs parallel processing
to generate multiple diagram candidates for comparison.
"""

import streamlit as st
import asyncio
import base64
import json
from io import BytesIO
from PIL import Image
from pathlib import Path
import sys
import os
from datetime import datetime

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

print("DEBUG: Importing agents...")
import yaml
import shutil
from utils.token_tracker import get_tracker
configs_dir = Path(__file__).parent / "configs"
config_path = configs_dir / "model_config.yaml"
template_path = configs_dir / "model_config.template.yaml"

if not config_path.exists() and template_path.exists():
    print(f"DEBUG: {config_path.name} not found. Auto-generating from template")
    shutil.copy2(template_path, config_path)
try:
    from agents.planner_agent import PlannerAgent
    print("DEBUG: Imported PlannerAgent")
    from agents.visualizer_agent import VisualizerAgent
    from agents.stylist_agent import StylistAgent
    from agents.critic_agent import CriticAgent
    from agents.retriever_agent import RetrieverAgent
    from agents.vanilla_agent import VanillaAgent
    from agents.polish_agent import PolishAgent
    print("DEBUG: Imported all agents")
    from utils import config
    from utils.paperviz_processor import PaperVizProcessor
    print("DEBUG: Imported utils")

    model_config_data = {}
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            model_config_data = yaml.safe_load(f) or {}

    def get_config_val(section, key, env_var, default=""):
        val = os.getenv(env_var)
        if not val and section in model_config_data:
            val = model_config_data[section].get(key)
        return val or default

except ImportError as e:
    print(f"DEBUG: ImportError: {e}")
    import traceback
    traceback.print_exc()
    raise e
except Exception as e:
    print(f"DEBUG: Exception during import: {e}")
    import traceback
    traceback.print_exc()
    raise e

st.set_page_config(
    layout="wide",
    page_title="PaperBanana Parallel Demo",
    page_icon="🍌"
)

def clean_text(text):
    """Clean text by removing invalid UTF-8 surrogate characters."""
    if not text:
        return text
    if isinstance(text, str):
        # Remove surrogate characters that cause UnicodeEncodeError
        return text.encode('utf-8', errors='ignore').decode('utf-8', errors='ignore')
    return text

def base64_to_image(b64_str):
    """Convert base64 string to PIL Image."""
    if not b64_str:
        return None
    try:
        if "," in b64_str:
            b64_str = b64_str.split(",")[1]
        image_data = base64.b64decode(b64_str)
        return Image.open(BytesIO(image_data))
    except Exception:
        return None

def create_sample_inputs(method_content, caption, diagram_type="Pipeline", aspect_ratio="16:9", num_copies=10, max_critic_rounds=3):
    """Create multiple copies of the input data for parallel processing."""
    base_input = {
        "filename": "demo_input",
        "caption": caption,
        "content": method_content,
        "visual_intent": caption,
        "additional_info": {
            "rounded_ratio": aspect_ratio
        },
        "max_critic_rounds": max_critic_rounds  # Add critic rounds control
    }
    
    # Create num_copies identical inputs, each with a unique identifier
    inputs = []
    for i in range(num_copies):
        input_copy = base_input.copy()
        input_copy["filename"] = f"demo_input_candidate_{i}"
        input_copy["candidate_id"] = i
        inputs.append(input_copy)
    
    return inputs

async def process_parallel_candidates(data_list, exp_mode="dev_planner_critic", retrieval_setting="auto", main_model_name="", image_gen_model_name=""):
    """Process multiple candidates in parallel using PaperVizProcessor."""
    # Create experiment config
    exp_config = config.ExpConfig(
        dataset_name="Demo",
        split_name="demo",
        exp_mode=exp_mode,
        retrieval_setting=retrieval_setting,
        main_model_name=main_model_name,
        image_gen_model_name=image_gen_model_name,
        work_dir=Path(__file__).parent,
    )
    
    # Initialize processor with all agents
    processor = PaperVizProcessor(
        exp_config=exp_config,
        vanilla_agent=VanillaAgent(exp_config=exp_config),
        planner_agent=PlannerAgent(exp_config=exp_config),
        visualizer_agent=VisualizerAgent(exp_config=exp_config),
        stylist_agent=StylistAgent(exp_config=exp_config),
        critic_agent=CriticAgent(exp_config=exp_config),
        retriever_agent=RetrieverAgent(exp_config=exp_config),
        polish_agent=PolishAgent(exp_config=exp_config),
    )
    
    # Process all candidates in parallel (concurrency controlled by processor)
    results = []
    concurrent_num = 10  # Process all 10 in parallel
    
    async for result_data in processor.process_queries_batch(
        data_list, max_concurrent=concurrent_num, do_eval=False
    ):
        results.append(result_data)
    
    return results

async def refine_image_with_nanoviz(image_bytes, edit_prompt, aspect_ratio="21:9", image_size="2K"):
    """
    Refine an image using an Image Editing API.
    Supports OpenRouter (priority), Google API key, and Vertex AI ADC as fallback.
    
    Args:
        image_bytes: Image data in bytes
        edit_prompt: Text description of desired changes
        aspect_ratio: Output aspect ratio (21:9, 16:9, 3:2)
        image_size: Output resolution (2K or 4K)
    
    Returns:
        Tuple of (edited_image_bytes, success_message)
    """
    image_model = get_config_val("defaults", "image_gen_model_name", "IMAGE_GEN_MODEL_NAME", "")

    # Encode image as base64 data URL for OpenRouter
    image_b64 = base64.b64encode(image_bytes).decode("utf-8")
    image_data_url = f"data:image/jpeg;base64,{image_b64}"

    # --- Path 1: OpenRouter (preferred, matches main pipeline priority) ---
    try:
        from utils.generation_utils import call_openrouter_image_generation_with_retry_async
        _has_openrouter = True
    except ImportError:
        _has_openrouter = False
    openrouter_api_key = get_config_val("api_keys", "openrouter_api_key", "OPENROUTER_API_KEY", "")
    if _has_openrouter and openrouter_api_key:
        try:
            contents = [
                {"type": "image", "data": image_b64, "mime_type": "image/jpeg"},
                {"type": "text", "text": edit_prompt},
            ]
            config = {
                "system_prompt": "",
                "temperature": 1.0,
                "aspect_ratio": aspect_ratio,
                "image_size": image_size,
            }
            result = await call_openrouter_image_generation_with_retry_async(
                model_name=image_model,
                contents=contents,
                config=config,
                max_attempts=3,
                retry_delay=10,
                error_context="refine_image",
            )
            if result and result[0] != "Error":
                return base64.b64decode(result[0]), "✅ Image refined successfully! (via OpenRouter)"
        except Exception as e:
            print(f"OpenRouter refine failed: {e}, falling back to Google API key...")

    # --- Path 2 & 3: Gemini native SDK (Google API key or Vertex AI ADC) ---
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        return None, "❌ Error: google-genai SDK not installed and OpenRouter unavailable."

    google_api_key = get_config_val("api_keys", "google_api_key", "GOOGLE_API_KEY", "")
    project_id = get_config_val("google_cloud", "project_id", "GOOGLE_CLOUD_PROJECT", "")

    if google_api_key:
        client = genai.Client(api_key=google_api_key)
        via = "Google API key"
    elif project_id:
        location = get_config_val("google_cloud", "location", "GOOGLE_CLOUD_LOCATION", "global")
        client = genai.Client(vertexai=True, project=project_id, location=location)
        via = "Vertex AI"
    else:
        return None, "❌ Error: No API credentials configured. Set OPENROUTER_API_KEY, GOOGLE_API_KEY, or configure Vertex AI project in configs/model_config.yaml."

    try:
        contents = [
            types.Part.from_text(text=edit_prompt),
            types.Part.from_bytes(mime_type="image/jpeg", data=image_bytes),
        ]
        gen_config = types.GenerateContentConfig(
            temperature=1.0,
            max_output_tokens=8192,
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(
                aspect_ratio=aspect_ratio,
                image_size=image_size,
            ),
        )
        response = await asyncio.to_thread(
            client.models.generate_content,
            model=image_model,
            contents=contents,
            config=gen_config,
        )
        if response.candidates and response.candidates[0].content.parts:
            for part in response.candidates[0].content.parts:
                if hasattr(part, "inline_data") and part.inline_data:
                    edited_image_data = part.inline_data.data
                    if isinstance(edited_image_data, bytes):
                        return edited_image_data, f"✅ Image refined successfully! (via {via})"
                    elif isinstance(edited_image_data, str):
                        return base64.b64decode(edited_image_data), f"✅ Image refined successfully! (via {via})"
        return None, f"❌ No image data found in {via} response"
    except Exception as e:
        return None, f"❌ {via} error: {str(e)}"


def get_evolution_stages(result, exp_mode):
    """Extract all evolution stages (images and descriptions) from the result."""
    task_name = "diagram"
    stages = []
    
    # Stage 1: Planner output
    planner_img_key = f"target_{task_name}_desc0_base64_jpg"
    planner_desc_key = f"target_{task_name}_desc0"
    if planner_img_key in result and result[planner_img_key]:
        stages.append({
            "name": "📋 Planner",
            "image_key": planner_img_key,
            "desc_key": planner_desc_key,
            "description": "Initial diagram plan based on method content"
        })
    
    # Stage 2: Stylist output (only for demo_full)
    if exp_mode == "demo_full":
        stylist_img_key = f"target_{task_name}_stylist_desc0_base64_jpg"
        stylist_desc_key = f"target_{task_name}_stylist_desc0"
        if stylist_img_key in result and result[stylist_img_key]:
            stages.append({
                "name": "✨ Stylist",
                "image_key": stylist_img_key,
                "desc_key": stylist_desc_key,
                "description": "Stylistically refined description"
            })
    
    # Stage 3+: Critic iterations
    for round_idx in range(4):  # Check up to 4 rounds
        critic_img_key = f"target_{task_name}_critic_desc{round_idx}_base64_jpg"
        critic_desc_key = f"target_{task_name}_critic_desc{round_idx}"
        critic_sugg_key = f"target_{task_name}_critic_suggestions{round_idx}"
        
        if critic_img_key in result and result[critic_img_key]:
            stages.append({
                "name": f"🔍 Critic Round {round_idx}",
                "image_key": critic_img_key,
                "desc_key": critic_desc_key,
                "suggestions_key": critic_sugg_key,
                "description": f"Refined after critic feedback (iteration {round_idx})"
            })
    
    return stages

def display_candidate_result(result, candidate_id, exp_mode):
    """Display a single candidate result."""
    task_name = "diagram"
    
    # Determine which image to show based on exp_mode
    # For demo modes, always try to find the last critic round
    final_image_key = None
    final_desc_key = None
    
    # Try to find the last critic round
    for round_idx in range(3, -1, -1):  # Check rounds 3, 2, 1, 0
        image_key = f"target_{task_name}_critic_desc{round_idx}_base64_jpg"
        if image_key in result and result[image_key]:
            final_image_key = image_key
            final_desc_key = f"target_{task_name}_critic_desc{round_idx}"
            break
    
    # Fallback if no critic rounds completed
    if not final_image_key:
        if exp_mode == "demo_full":
            # demo_full uses stylist before visualizer
            final_image_key = f"target_{task_name}_stylist_desc0_base64_jpg"
            final_desc_key = f"target_{task_name}_stylist_desc0"
        else:
            # demo_planner_critic uses planner output
            final_image_key = f"target_{task_name}_desc0_base64_jpg"
            final_desc_key = f"target_{task_name}_desc0"
    
    # Display the final image
    if final_image_key and final_image_key in result:
        img = base64_to_image(result[final_image_key])
        if img:
            st.image(img, width="stretch", caption=f"Candidate {candidate_id} (Final)")
            
            # Add download button
            buffered = BytesIO()
            img.save(buffered, format="PNG")
            st.download_button(
                label="⬇️ Download",
                data=buffered.getvalue(),
                file_name=f"candidate_{candidate_id}.png",
                mime="image/png",
                key=f"download_candidate_{candidate_id}",
                width="stretch"
            )
        else:
            st.error(f"Failed to decode image for Candidate {candidate_id}")
    else:
        st.warning(f"No image generated for Candidate {candidate_id}")
    
    # Show evolution timeline in an expander
    stages = get_evolution_stages(result, exp_mode)
    if len(stages) > 1:
        with st.expander(f"🔄 View Evolution Timeline ({len(stages)} stages)", expanded=False):
            st.caption("See how the diagram evolved through different pipeline stages")
            
            for idx, stage in enumerate(stages):
                st.markdown(f"### {stage['name']}")
                st.caption(stage['description'])
                
                # Display the image for this stage
                stage_img = base64_to_image(result.get(stage['image_key']))
                if stage_img:
                    st.image(stage_img, width="stretch")
                
                # Show description
                if stage['desc_key'] in result:
                    with st.expander(f"📝 Description", expanded=False):
                        cleaned_desc = clean_text(result[stage['desc_key']])
                        st.write(cleaned_desc)
                
                # Show critic suggestions if available
                if 'suggestions_key' in stage and stage['suggestions_key'] in result:
                    suggestions = result[stage['suggestions_key']]
                    with st.expander(f"💡 Critic Suggestions", expanded=False):
                        cleaned_sugg = clean_text(suggestions)
                        if cleaned_sugg.strip() == "No changes needed.":
                            st.success("✅ No changes needed - iteration stopped.")
                        else:
                            st.write(cleaned_sugg)
                
                # Add separator between stages (except for the last one)
                if idx < len(stages) - 1:
                    st.divider()
    else:
        # If only one stage, show description in simpler expander
        with st.expander(f"📝 View Description", expanded=False):
            if final_desc_key and final_desc_key in result:
                # Clean the text to remove invalid UTF-8 characters
                cleaned_desc = clean_text(result[final_desc_key])
                st.write(cleaned_desc)
            else:
                st.info("No description available")

def main():
    st.title("🍌 PaperBanana Demo")
    st.markdown("AI-powered scientific diagram generation and refinement")
    
    # Create tabs
    tab1, tab2, tab3 = st.tabs(["📊 Generate Candidates", "✨ Refine Image", "📦 Batch Run"])
    
    # ==================== TAB 1: Generate Candidates ====================
    with tab1:
        st.markdown("### Generate multiple diagram candidates from your method section and caption")
        
        # Sidebar configuration for Tab 1
        with st.sidebar:
            st.title("⚙️ Generation Settings")
            
            exp_mode = st.selectbox(
                "Pipeline Mode",
                ["demo_full", "demo_planner_critic"],
                index=0,
                key="tab1_exp_mode",
                help="Select which agent pipeline to use"
            )
            
            mode_info = {
                "demo_planner_critic": "Retriever → Planner → Visualizer → Critic → Visualizer (no Stylist)",
                "demo_full": "Retriever → Planner → Stylist → Visualizer → Critic → Visualizer. (The stylist can make the diagram more aesthetically pleasing, but prone to be overly simplied. So we recommend trying both modes and select the best one)"
            }
            st.info(f"**Pipeline:** {mode_info[exp_mode]}")
            
            retrieval_setting = st.selectbox(
                "Retrieval Setting",
                ["auto", "manual", "random", "none"],
                index=0,
                key="tab1_retrieval_setting",
                help="How to retrieve reference diagrams: auto (automatic selection), manual (use specified references), random (random selection), none (no retrieval)"
            )
            
            num_candidates = st.number_input(
                "Number of Candidates",
                min_value=1,
                max_value=20,
                value=10,
                key="tab1_num_candidates",
                help="How many parallel candidates to generate"
            )
            
            aspect_ratio = st.selectbox(
                "Aspect Ratio",
                ["21:9", "16:9", "3:2"],
                key="tab1_aspect_ratio",
                help="Aspect ratio for the generated diagrams"
            )
            
            max_critic_rounds = st.number_input(
                "Max Critic Rounds",
                min_value=1,
                max_value=5,
                value=3,
                key="tab1_max_critic_rounds",
                help="Maximum number of critic refinement iterations"
            )
            
            default_model = get_config_val("defaults", "main_model_name", "MAIN_MODEL_NAME", "gemini-3.1-pro-preview")
            text_model_presets = [default_model] if default_model else ["gemini-3.1-pro-preview"]
            if "gemini-3-flash-preview" not in text_model_presets:
                text_model_presets.append("gemini-3-flash-preview")
            if "gemini-3.1-pro-preview" not in text_model_presets:
                text_model_presets.insert(0, "gemini-3.1-pro-preview")
            text_model_presets.append("Custom")
            text_model_selection = st.selectbox(
                "Main Model Name",
                text_model_presets,
                index=0,
                key="tab1_model_name",
                help="Vision-language model for understanding and describing diagrams"
            )
            if text_model_selection == "Custom":
                main_model_name = st.text_input(
                    "Custom Main Model",
                    value="",
                    key="tab1_main_model_name_custom",
                    placeholder="e.g., openrouter/google/gemini-3.1-pro"
                )
            else:
                main_model_name = text_model_selection

            default_image_model = get_config_val("defaults", "image_gen_model_name", "IMAGE_GEN_MODEL_NAME", "gemini-3.1-flash-image-preview")
            image_model_presets = [default_image_model] if default_image_model else ["gemini-3.1-flash-image-preview"]
            if "gemini-3-pro-image-preview" not in image_model_presets:
                image_model_presets.append("gemini-3-pro-image-preview")
            if "gemini-3.1-flash-image-preview" not in image_model_presets:
                image_model_presets.insert(0, "gemini-3.1-flash-image-preview")
            if "gpt-image-2" not in image_model_presets:
                image_model_presets.append("gpt-image-2")
            if "openrouter/openai/gpt-image-2" not in image_model_presets:
                image_model_presets.append("openrouter/openai/gpt-image-2")
            image_model_presets.append("Custom")
            image_model_selection = st.selectbox(
                "Image Generation Model Name",
                image_model_presets,
                index=0,
                key="tab1_image_model_name",
                help="Model for generating diagram images"
            )
            if image_model_selection == "Custom":
                image_gen_model_name = st.text_input(
                    "Custom Image Generation Model",
                    value="",
                    key="tab1_image_gen_model_name_custom",
                    placeholder="e.g., openrouter/openai/gpt-image-1"
                )
            else:
                image_gen_model_name = image_model_selection
        
        st.divider()
        
        # Input section
        st.markdown("## 📝 Input")
        
        # Example content
        example_method = r"""## Methodology: The PaperBanana Framework
        
        In this section, we present the architecture of PaperBanana, a reference-driven agentic framework for automated academic illustration. As illustrated in Figure \ref{fig:methodology_diagram}, PaperBanana orchestrates a collaborative team of five specialized agents—Retriever, Planner, Stylist, Visualizer, and Critic—to transform raw scientific content into publication-quality diagrams and plots. (See Appendix \ref{app_sec:agent_prompts} for prompts)

### Retriever Agent

Given the source context $S$ and the communicative intent $C$, the Retriever Agent identifies $N$ most relevant examples $\mathcal{E} = \{E_n\}_{n=1}^{N} \subset \mathcal{R}$ from the fixed reference set $\mathcal{R}$ to guide the downstream agents. As defined in Section \ref{sec:task_formulation}, each example $E_i \in \mathcal{R}$ is a triplet $(S_i, C_i, I_i)$.
To leverage the reasoning capabilities of VLMs, we adopt a generative retrieval approach where the VLM performs selection over candidate metadata:
$$
\mathcal{E} = \text{VLM}_{\text{Ret}} \left( S, C, \{ (S_i, C_i) \}_{E_i \in \mathcal{R}} \right)
$$
Specifically, the VLM is instructed to rank candidates by matching both research domain (e.g., Agent & Reasoning) and diagram type (e.g., pipeline, architecture), with visual structure being prioritized over topic similarity. By explicitly reasoned selection of reference illustrations $I_i$ whose corresponding contexts $(S_i, C_i)$ best match the current requirements, the Retriever provides a concrete foundation for both structural logic and visual style.

### Planner Agent

The Planner Agent serves as the cognitive core of the system. It takes the source context $S$, communicative intent $C$, and retrieved examples $\mathcal{E}$ as inputs. By performing in-context learning from the demonstrations in $\mathcal{E}$, the Planner translates the unstructured or structured data in $S$ into a comprehensive and detailed textual description $P$ of the target illustration:
$$
P = \text{VLM}_{\text{plan}}(S, C, \{ (S_i, C_i, I_i) \}_{E_i \in \mathcal{E}})
$$

### Stylist Agent

To ensure the output adheres to the aesthetic standards of modern academic manuscripts, the Stylist Agent acts as a design consultant.
A primary challenge lies in defining a comprehensive “academic style,” as manual definitions are often incomplete.
To address this, the Stylist traverses the entire reference collection $\mathcal{R}$ to automatically synthesize an *Aesthetic Guideline* $\mathcal{G}$ covering key dimensions such as color palette, shapes and containers, lines and arrows, layout and composition, and typography and icons (see Appendix \ref{app_sec:auto_summarized_style_guide} for the summarized guideline and implementation details). Armed with this guideline, the Stylist refines each initial description $P$ into a stylistically optimized version $P^*$:
$$
P^* = \text{VLM}_{\text{style}}(P, \mathcal{G})
$$
This ensures that the final illustration is not only accurate but also visually professional.

### Visualizer Agent

After receiving the stylistically optimized description $P^*$, the Visualizer Agent collaborates with the Critic Agent to render academic illustrations and iteratively refine their quality. The Visualizer Agent leverages an image generation model to transform textual descriptions into visual output. In each iteration $t$, given a description $P_t$, the Visualizer generates:
$$
I_t = \text{Image-Gen}(P_t)
$$
where the initial description $P_0$ is set to $P^*$.

### Critic Agent

The Critic Agent forms a closed-loop refinement mechanism with the Visualizer by closely examining the generated image $I_t$ and providing refined description $P_{t+1}$ to the Visualizer. Upon receiving the generated image $I_t$ at iteration $t$, the Critic inspects it against the original source context $(S, C)$ to identify factual misalignments, visual glitches, or areas for improvement. It then provides targeted feedback and produces a refined description $P_{t+1}$ that addresses the identified issues:
$$
P_{t+1} = \text{VLM}_{\text{critic}}(I_t, S, C, P_t)
$$
This revised description is then fed back to the Visualizer for regeneration. The Visualizer-Critic loop iterates for $T=3$ rounds, with the final output being $I = I_T$. This iterative refinement process ensures that the final illustration meets the high standards required for academic dissemination.

### Extension to Statistical Plots

The framework extends to statistical plots by adjusting the Visualizer and Critic agents. For numerical precision, the Visualizer converts the description $P_t$ into executable Python Matplotlib code: $I_t = \text{VLM}_{\text{code}}(P_t)$. The Critic evaluates the rendered plot and generates a refined description $P_{t+1}$ addressing inaccuracies or imperfections: $P_{t+1} = \text{VLM}_{\text{critic}}(I_t, S, C, P_t)$. The same $T=3$ round iterative refinement process applies. While we prioritize this code-based approach for accuracy, we also explore direct image generation in Section \ref{sec:discussion}. See Appendix \ref{app_sec:plot_agent_prompt} for adjusted prompts."""

        example_caption = "Figure 1: Overview of our PaperBanana framework. Given the source context and communicative intent, we first apply a Linear Planning Phase to retrieve relevant reference examples and synthesize a stylistically optimized description. We then use an Iterative Refinement Loop (consisting of Visualizer and Critic agents) to transform the description into visual output and conduct multi-round refinements to produce the final academic illustration."
        
        col_input1, col_input2 = st.columns([3, 2])
        
        with col_input1:
            # Example selector for method content
            method_example = st.selectbox(
                "Load Example (Method)",
                ["None", "PaperBanana Framework"],
                key="method_example_selector"
            )
            
            # Set value based on example selection or session state
            if method_example == "PaperBanana Framework":
                method_value = example_method
            else:
                method_value = st.session_state.get("method_content", "")
            
            method_content = st.text_area(
                "Method Section Content (Markdown recommended)",
                value=method_value,
                height=250,
                placeholder="Paste the method section content here...",
                help="The method section from the paper that describes the approach. Markdown format is recommended."
            )
        
        with col_input2:
            # Example selector for caption
            caption_example = st.selectbox(
                "Load Example (Caption)",
                ["None", "PaperBanana Framework"],
                key="caption_example_selector"
            )
            
            # Set value based on example selection or session state
            if caption_example == "PaperBanana Framework":
                caption_value = example_caption
            else:
                caption_value = st.session_state.get("caption", "")
            
            caption = st.text_area(
                "Figure Caption (Markdown recommended)",
                value=caption_value,
                height=250,
                placeholder="Enter the figure caption...",
                help="The caption or description of the figure to generate. Markdown format is recommended."
            )
        
        # Process button
        if st.button("🚀 Generate Candidates", type="primary", width="stretch"):
            if not method_content or not caption:
                st.error("Please provide both method content and caption!")
            else:
                # Reset token tracker for new generation
                tracker = get_tracker()
                tracker.reset()
                
                # Save to session state
                st.session_state["method_content"] = method_content
                st.session_state["caption"] = caption
                
                with st.spinner(f"Generating {num_candidates} candidates in parallel... This may take a few minutes."):
                    # Create input data list
                    input_data_list = create_sample_inputs(
                        method_content=method_content,
                        caption=caption,
                        aspect_ratio=aspect_ratio,
                        num_copies=num_candidates,
                        max_critic_rounds=max_critic_rounds
                    )
                    
                    # Process in parallel
                    try:
                        results = asyncio.run(process_parallel_candidates(
                            input_data_list,
                            exp_mode=exp_mode,
                            retrieval_setting=retrieval_setting,
                            main_model_name=main_model_name,
                            image_gen_model_name=image_gen_model_name
                        ))
                        st.session_state["results"] = results
                        st.session_state["exp_mode"] = exp_mode
                        timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        st.session_state["timestamp"] = timestamp_str
                        
                        # Save results to JSON file
                        try:
                            # Create results directory if it doesn't exist
                            results_dir = Path(__file__).parent / "results" / "demo"
                            results_dir.mkdir(parents=True, exist_ok=True)
                            
                            # Generate filename with timestamp
                            json_filename = results_dir / f"demo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                            
                            # Save to JSON with proper encoding handling (like main.py)
                            with open(json_filename, "w", encoding="utf-8", errors="surrogateescape") as f:
                                json_string = json.dumps(results, ensure_ascii=False, indent=4)
                                # Clean invalid UTF-8 characters
                                json_string = json_string.encode("utf-8", "ignore").decode("utf-8")
                                f.write(json_string)
                            
                            st.session_state["json_file"] = str(json_filename)
                            
                            # Display token usage statistics
                            tracker = get_tracker()
                            stats = tracker.get_stats()
                            
                            st.success(f"✅ Successfully generated {len(results)} candidates!")
                            st.info(f"💾 Results saved to: `{json_filename.name}`")
                            
                            # Display token usage in an expander
                            with st.expander("📊 Token Usage Statistics", expanded=False):
                                col1, col2, col3, col4, col5 = st.columns(5)
                                with col1:
                                    st.metric("Total Calls", stats.total_calls)
                                with col2:
                                    st.metric("Input Tokens", f"{stats.total_input_tokens:,}")
                                with col3:
                                    st.metric("Output Tokens", f"{stats.total_output_tokens:,}")
                                with col4:
                                    st.metric("Est. Cost", f"${stats.total_cost_usd:.4f}")
                                with col5:
                                    st.metric("Avg Time", f"{stats.avg_duration_ms / 1000:.1f}s")
                                
                                if stats.by_agent:
                                    st.markdown("**By Agent:**")
                                    agent_data = []
                                    for agent, data in sorted(stats.by_agent.items()):
                                        avg_time = data['duration_ms'] / data['calls'] if data['calls'] > 0 else 0
                                        agent_data.append({
                                            "Agent": agent,
                                            "Calls": data["calls"],
                                            "Input": f"{data['input']:,}",
                                            "Output": f"{data['output']:,}",
                                            "Cost": f"${data['cost']:.4f}",
                                            "Avg Time": f"{avg_time / 1000:.1f}s"
                                        })
                                    st.table(agent_data)
                                
                                if stats.by_model:
                                    st.markdown("**By Model:**")
                                    model_data = []
                                    for model, data in sorted(stats.by_model.items()):
                                        avg_time = data['duration_ms'] / data['calls'] if data['calls'] > 0 else 0
                                        model_data.append({
                                            "Model": model,
                                            "Calls": data["calls"],
                                            "Input": f"{data['input']:,}",
                                            "Output": f"{data['output']:,}",
                                            "Cost": f"${data['cost']:.4f}",
                                            "Avg Time": f"{avg_time / 1000:.1f}s"
                                        })
                                    st.table(model_data)
                                
                                # Save token usage to file
                                token_usage_file = results_dir / f"token_usage_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                                tracker.save_to_file(token_usage_file)
                                st.info(f"📈 Token usage saved to: `{token_usage_file.name}`")
                        except Exception as e:
                            st.warning(f"⚠️ Generated {len(results)} candidates, but failed to save JSON: {e}")
                    except Exception as e:
                        st.error(f"Error during processing: {e}")
                        import traceback
                        st.code(traceback.format_exc())
        
        # Display results
        if "results" in st.session_state and st.session_state["results"]:
            results = st.session_state["results"]
            current_mode = st.session_state.get("exp_mode", exp_mode)
            timestamp = st.session_state.get("timestamp", "N/A")
            
            st.divider()
            st.markdown("## 🎨 Generated Candidates")
            st.caption(f"Generated at: {timestamp} | Pipeline: {mode_info.get(current_mode, current_mode)}")
            
            # Show JSON file download if available
            if "json_file" in st.session_state:
                json_file_path = Path(st.session_state["json_file"])
                if json_file_path.exists():
                    col1, col2 = st.columns([3, 1])
                    with col1:
                        try:
                            display_path = json_file_path.relative_to(Path.cwd())
                        except ValueError:
                            # If not in cwd, use absolute path or just the name
                            display_path = json_file_path.absolute()
                        st.info(f"📄 Results saved to: `{display_path}`")
                    with col2:
                        with open(json_file_path, "r", encoding="utf-8") as f:
                            json_data = f.read()
                        st.download_button(
                            label="⬇️ Download JSON",
                            data=json_data,
                            file_name=json_file_path.name,
                            mime="application/json",
                            width="stretch"
                        )
            
            # Display results in a grid (3 columns)
            num_cols = 3
            num_results = len(results)
            
            for row_start in range(0, num_results, num_cols):
                cols = st.columns(num_cols)
                for col_idx in range(num_cols):
                    result_idx = row_start + col_idx
                    if result_idx < num_results:
                        with cols[col_idx]:
                            display_candidate_result(results[result_idx], result_idx, current_mode)
            
            # Add ZIP download button
            st.divider()
            st.markdown("### 💾 Batch Download")
            
            try:
                import zipfile
                
                zip_buffer = BytesIO()
                with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
                    task_name = "diagram"
                    
                    for candidate_id, result in enumerate(results):
                        
                        # Find the final image key (same logic as display)
                        final_image_key = None
                        
                        # Try to find the last critic round
                        for round_idx in range(3, -1, -1):
                            image_key = f"target_{task_name}_critic_desc{round_idx}_base64_jpg"
                            if image_key in result and result[image_key]:
                                final_image_key = image_key
                                break
                        
                        # Fallback if no critic rounds completed
                        if not final_image_key:
                            if current_mode == "demo_full":
                                final_image_key = f"target_{task_name}_stylist_desc0_base64_jpg"
                            else:
                                final_image_key = f"target_{task_name}_desc0_base64_jpg"
                        
                        if final_image_key and final_image_key in result:
                            img = base64_to_image(result[final_image_key])
                            if img:
                                img_buffer = BytesIO()
                                img.save(img_buffer, format="PNG")
                                zip_file.writestr(
                                    f"candidate_{candidate_id}.png",
                                    img_buffer.getvalue()
                                )
                
                zip_buffer.seek(0)
                st.download_button(
                    label="⬇️ Download ZIP",
                    data=zip_buffer.getvalue(),
                    file_name=f"paperbanana_candidates_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip",
                    mime="application/zip",
                    width="stretch"
                )
                st.success("ZIP file ready for download!")
            except Exception as e:
                st.error(f"Failed to create ZIP: {e}")
    
    # ==================== TAB 2: Refine Image ====================
    with tab2:
        st.markdown("### Refine and upscale your diagram to high resolution (2K/4K)")
        st.caption("Upload an image from the candidates or any diagram, describe changes, and generate a high-res version")
        
        # Sidebar for refinement settings
        with st.sidebar:
            st.title("✨ Refinement Settings")
            
            refine_resolution = st.selectbox(
                "Target Resolution",
                ["2K", "4K"],
                index=0,
                key="refine_resolution",
                help="Higher resolution takes longer but produces better quality"
            )
            
            refine_aspect_ratio = st.selectbox(
                "Aspect Ratio",
                ["21:9", "16:9", "3:2"],
                index=0,
                key="refine_aspect_ratio",
                help="Aspect ratio for the refined image"
            )
        
        st.divider()
        
        # Upload section
        st.markdown("## 📤 Upload Image")
        uploaded_file = st.file_uploader(
            "Choose an image file",
            type=["png", "jpg", "jpeg"],
            help="Upload the diagram you want to refine"
        )
        
        if uploaded_file is not None:
            # Display uploaded image
            uploaded_image = Image.open(uploaded_file)
            col1, col2 = st.columns(2)
            
            with col1:
                st.markdown("### Original Image")
                st.image(uploaded_image, width="stretch")
            
            with col2:
                st.markdown("### Edit Instructions")
                edit_prompt = st.text_area(
                    "Describe the changes you want",
                    height=200,
                    placeholder="E.g., 'Change the color scheme to match academic paper style' or 'Make the text larger and bolder' or 'Keep everything the same but output in higher resolution'",
                    help="Describe what you want to change or use 'Keep everything the same' for just upscaling",
                    key="edit_prompt"
                )
                
                if st.button("✨ Refine Image", type="primary", width="stretch"):
                    if not edit_prompt:
                        st.error("Please provide edit instructions!")
                    else:
                        with st.spinner(f"Refining image to {refine_resolution} resolution... This may take a minute."):
                            try:
                                # Convert PIL image to bytes
                                img_byte_arr = BytesIO()
                                uploaded_image.save(img_byte_arr, format='JPEG')
                                image_bytes = img_byte_arr.getvalue()
                                
                                # Call nanoviz API
                                refined_bytes, message = asyncio.run(
                                    refine_image_with_nanoviz(
                                        image_bytes=image_bytes,
                                        edit_prompt=edit_prompt,
                                        aspect_ratio=refine_aspect_ratio,
                                        image_size=refine_resolution
                                    )
                                )
                                
                                if refined_bytes:
                                    st.session_state["refined_image"] = refined_bytes
                                    st.session_state["refine_timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                    st.success(message)
                                    st.rerun()
                                else:
                                    st.error(message)
                            except Exception as e:
                                st.error(f"Error during refinement: {e}")
                                import traceback
                                st.code(traceback.format_exc())
            
            # Display refined result if available
            if "refined_image" in st.session_state:
                st.divider()
                st.markdown("## 🎨 Refined Result")
                st.caption(f"Generated at: {st.session_state.get('refine_timestamp', 'N/A')} | Resolution: {refine_resolution}")
                
                col1, col2 = st.columns(2)
                
                with col1:
                    st.markdown("### Before")
                    st.image(uploaded_image, width="stretch")
                
                with col2:
                    st.markdown(f"### After ({refine_resolution})")
                    refined_image = Image.open(BytesIO(st.session_state["refined_image"]))
                    st.image(refined_image, width="stretch")
                    
                    # Download button
                    st.download_button(
                        label=f"⬇️ Download {refine_resolution} Image",
                        data=st.session_state["refined_image"],
                        file_name=f"refined_{refine_resolution}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png",
                        mime="image/png",
                        width="stretch"
                    )

    # ==================== TAB 3: Batch Run ====================
    with tab3:
        st.markdown("### Batch processing: generate diagrams from a JSON list of items")
        st.caption('Upload a JSON file containing a list of `{"content": "...", "caption": "..."}` objects.')

        with st.expander("⚙️ Batch Settings", expanded=True):
            bc1, bc2, bc3, bc4 = st.columns(4)
            with bc1:
                batch_exp_mode = st.selectbox(
                    "Pipeline Mode",
                    ["demo_full", "demo_planner_critic"],
                    index=0,
                    key="batch_exp_mode",
                )
                batch_retrieval_setting = st.selectbox(
                    "Retrieval Setting",
                    ["auto", "manual", "random", "none"],
                    index=0,
                    key="batch_retrieval_setting",
                )
            with bc2:
                batch_num_candidates = st.number_input(
                    "Candidates per Item",
                    min_value=1,
                    max_value=10,
                    value=3,
                    key="batch_num_candidates",
                )
                batch_max_critic_rounds = st.number_input(
                    "Max Critic Rounds",
                    min_value=1,
                    max_value=5,
                    value=2,
                    key="batch_max_critic_rounds",
                )
            with bc3:
                batch_aspect_ratio = st.selectbox(
                    "Aspect Ratio",
                    ["21:9", "16:9", "3:2"],
                    key="batch_aspect_ratio",
                )
                default_batch_main = get_config_val("defaults", "main_model_name", "MAIN_MODEL_NAME", "gemini-3.1-pro-preview")
                batch_main_model = st.text_input(
                    "Main Model",
                    value=default_batch_main,
                    key="batch_main_model",
                )
            with bc4:
                default_batch_img = get_config_val("defaults", "image_gen_model_name", "IMAGE_GEN_MODEL_NAME", "gemini-3.1-flash-image-preview")
                batch_image_model = st.text_input(
                    "Image Gen Model",
                    value=default_batch_img,
                    key="batch_image_model",
                )
                batch_resolution = st.selectbox(
                    "Output Resolution",
                    ["2K", "4K"],
                    index=0,
                    key="batch_resolution",
                    help="Target resolution for generated images",
                )
                batch_save_all = st.checkbox(
                    "Save all candidates",
                    value=True,
                    key="batch_save_all",
                    help="Save all candidates per item; uncheck to save only the first successful candidate",
                )

        st.divider()
        st.markdown("## 📂 Upload Batch JSON")
        st.caption('Expected format: `[{"content": "...", "caption": "..."}, ...]`')

        batch_json_file = st.file_uploader(
            "Choose a JSON file",
            type=["json"],
            key="batch_json_uploader",
            help='JSON array with objects having "content" and "caption" fields',
        )

        if batch_json_file is not None:
            try:
                batch_items = json.loads(batch_json_file.read().decode("utf-8"))
                if not isinstance(batch_items, list):
                    st.error("JSON must be a list (array) of objects.")
                else:
                    st.success(f"✅ Loaded **{len(batch_items)}** items from `{batch_json_file.name}`")

                    with st.expander(f"👁️ Preview (first {min(3, len(batch_items))} items)", expanded=False):
                        for i, it in enumerate(batch_items[:3]):
                            st.markdown(f"**Item {i}:**")
                            col_a, col_b = st.columns([3, 2])
                            with col_a:
                                preview_content = it.get("content", "")
                                st.text_area(
                                    "content",
                                    value=preview_content[:500] + ("..." if len(preview_content) > 500 else ""),
                                    height=80,
                                    key=f"preview_content_{i}",
                                    disabled=True,
                                )
                            with col_b:
                                preview_caption = it.get("caption", "")
                                st.text_area(
                                    "caption",
                                    value=preview_caption[:300] + ("..." if len(preview_caption) > 300 else ""),
                                    height=80,
                                    key=f"preview_caption_{i}",
                                    disabled=True,
                                )

                    total_candidates = len(batch_items) * batch_num_candidates
                    st.info(f"📊 Will generate up to **{total_candidates}** candidate images across {len(batch_items)} items ({batch_num_candidates} candidates each)")

                    if st.button("🚀 Run Batch", type="primary", key="batch_run_btn", width="stretch"):
                        batch_output_dir = Path(__file__).parent / "output" / f"batch_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                        batch_output_dir.mkdir(parents=True, exist_ok=True)

                        progress_bar = st.progress(0)
                        status_placeholder = st.empty()
                        batch_results_summary = []
                        task_name = "diagram"

                        tracker = get_tracker()
                        tracker.reset()

                        for item_idx, item in enumerate(batch_items):
                            item_content = item.get("content", "").strip()
                            item_caption = item.get("caption", "").strip()

                            short_caption = item_caption[:60] + ("..." if len(item_caption) > 60 else "")
                            status_placeholder.info(f"⏳ Processing item {item_idx + 1}/{len(batch_items)}: `{short_caption}`")

                            if not item_content or not item_caption:
                                batch_results_summary.append({
                                    "item_idx": item_idx,
                                    "status": "skipped",
                                    "reason": "Missing content or caption",
                                    "saved": 0,
                                })
                                progress_bar.progress((item_idx + 1) / len(batch_items))
                                continue

                            try:
                                input_data_list = create_sample_inputs(
                                    method_content=item_content,
                                    caption=item_caption,
                                    aspect_ratio=batch_aspect_ratio,
                                    num_copies=batch_num_candidates,
                                    max_critic_rounds=batch_max_critic_rounds,
                                )
                                for d in input_data_list:
                                    d["additional_info"]["image_size"] = batch_resolution

                                item_results = asyncio.run(process_parallel_candidates(
                                    input_data_list,
                                    exp_mode=batch_exp_mode,
                                    retrieval_setting=batch_retrieval_setting,
                                    main_model_name=batch_main_model,
                                    image_gen_model_name=batch_image_model,
                                ))

                                item_dir = batch_output_dir / f"item_{item_idx:03d}"
                                item_dir.mkdir(parents=True, exist_ok=True)

                                saved_count = 0
                                for cand_idx, result in enumerate(item_results):
                                    final_image_key = None
                                    for round_idx in range(3, -1, -1):
                                        ik = f"target_{task_name}_critic_desc{round_idx}_base64_jpg"
                                        if ik in result and result[ik]:
                                            final_image_key = ik
                                            break
                                    if not final_image_key:
                                        final_image_key = (
                                            f"target_{task_name}_stylist_desc0_base64_jpg"
                                            if batch_exp_mode == "demo_full"
                                            else f"target_{task_name}_desc0_base64_jpg"
                                        )

                                    if final_image_key and final_image_key in result and result[final_image_key]:
                                        img = base64_to_image(result[final_image_key])
                                        if img:
                                            img.save(item_dir / f"candidate_{cand_idx:02d}.png", format="PNG")
                                            saved_count += 1
                                            if not batch_save_all:
                                                break

                                with open(item_dir / "meta.json", "w", encoding="utf-8") as mf:
                                    json.dump(
                                        {"content": item_content, "caption": item_caption, "candidates_saved": saved_count},
                                        mf, ensure_ascii=False, indent=2,
                                    )

                                batch_results_summary.append({
                                    "item_idx": item_idx,
                                    "status": "success",
                                    "saved": saved_count,
                                    "output_path": str(item_dir),
                                })

                            except Exception as batch_item_err:
                                batch_results_summary.append({
                                    "item_idx": item_idx,
                                    "status": "error",
                                    "error": str(batch_item_err),
                                    "saved": 0,
                                })

                            progress_bar.progress((item_idx + 1) / len(batch_items))

                        status_placeholder.success(f"✅ Batch complete! Output saved to `{batch_output_dir}`")
                        st.session_state["batch_results"] = batch_results_summary
                        st.session_state["batch_output_dir"] = str(batch_output_dir)

                        batch_stats = tracker.get_stats()
                        with st.expander("📊 Token Usage", expanded=False):
                            bts1, bts2, bts3, bts4 = st.columns(4)
                            with bts1:
                                st.metric("Total Calls", batch_stats.total_calls)
                            with bts2:
                                st.metric("Input Tokens", f"{batch_stats.total_input_tokens:,}")
                            with bts3:
                                st.metric("Output Tokens", f"{batch_stats.total_output_tokens:,}")
                            with bts4:
                                st.metric("Est. Cost", f"${batch_stats.total_cost_usd:.4f}")

            except json.JSONDecodeError as je:
                st.error(f"Invalid JSON: {je}")

        # Show batch results from previous run
        if "batch_results" in st.session_state:
            batch_results_summary = st.session_state["batch_results"]
            batch_output_dir_str = st.session_state.get("batch_output_dir", "")

            st.divider()
            st.markdown("## 📊 Batch Results")
            st.info(f"📁 Output folder: `{batch_output_dir_str}`")

            success_count = sum(1 for r in batch_results_summary if r["status"] == "success")
            error_count = sum(1 for r in batch_results_summary if r["status"] == "error")
            skip_count = sum(1 for r in batch_results_summary if r["status"] == "skipped")
            total_saved = sum(r.get("saved", 0) for r in batch_results_summary)

            sc1, sc2, sc3, sc4 = st.columns(4)
            with sc1:
                st.metric("✅ Success", success_count)
            with sc2:
                st.metric("❌ Errors", error_count)
            with sc3:
                st.metric("⏭️ Skipped", skip_count)
            with sc4:
                st.metric("🖼️ Images Saved", total_saved)

            table_data = []
            for r in batch_results_summary:
                row = {"Item": r["item_idx"], "Status": r["status"], "Images Saved": r.get("saved", 0)}
                if r["status"] == "error":
                    row["Note"] = r.get("error", "")[:80]
                elif r["status"] == "skipped":
                    row["Note"] = r.get("reason", "")
                else:
                    row["Note"] = r.get("output_path", "")
                table_data.append(row)
            st.table(table_data)

            batch_out_path = Path(batch_output_dir_str)
            if batch_out_path.exists():
                try:
                    import zipfile as _zipfile
                    zip_buf = BytesIO()
                    with _zipfile.ZipFile(zip_buf, "w", _zipfile.ZIP_DEFLATED) as zf:
                        for img_path in sorted(batch_out_path.rglob("*.png")):
                            zf.write(img_path, arcname=img_path.relative_to(batch_out_path))
                    zip_buf.seek(0)
                    if zip_buf.getbuffer().nbytes > 0:
                        st.download_button(
                            label="⬇️ Download All Images (ZIP)",
                            data=zip_buf.getvalue(),
                            file_name=f"batch_output_{batch_out_path.name}.zip",
                            mime="application/zip",
                            width="stretch",
                        )
                except Exception as zip_err:
                    st.warning(f"Could not create ZIP: {zip_err}")


if __name__ == "__main__":
    main()
