# AI Ad Generator Pipeline

Generate Facebook/Meta ad creatives using AI video models (Seedance 2.0, Kling 3.0).

## Capabilities

- **11 ad styles**: CGI, animations, doctor avatars, UGC-style, VSL hooks, quiz ads, native long-form, advertorials, supplement-specific, beauty-specific, fashion-specific
- **5 hook types**: Pattern interrupt, result, question, controversy, curiosity
- **Batch generation**: Product brief → 10-20 video variations
- **Assembly**: Hook + body + CTA → finished 15-30s ads via ffmpeg

## Usage

```python
from ad_generator import AdGenerator

gen = AdGenerator()

# Generate prompts for a product
prompts = gen.generate_prompts(
    product="Collagen peptide supplement",
    niche="supplements",
    styles=["cgi_product", "doctor_avatar", "mechanism_animation"],
    hook_types=["result", "controversy"],
    count=10
)

# Submit to Replicate for generation
results = gen.submit_batch(prompts)

# Assemble multi-clip ads
gen.assemble_ad(
    hook_clip="hook_001.mp4",
    body_clip="body_001.mp4",
    cta_clip="cta_001.mp4",
    output="final_ad.mp4"
)
```

## Structure

```
ad_generator/
├── __init__.py
├── generator.py          # Main AdGenerator class
├── prompts/
│   ├── styles.py         # Per-style prompt templates
│   ├── hooks.py          # Hook formula templates
│   └── verticals.py      # Vertical-specific (supps, beauty, fashion)
├── scripts.py            # Script generation (LLM-powered)
├── assembly.py           # ffmpeg multi-clip assembly
└── README.md
```

## Models Used

| Model | Use Case | Cost |
|-------|----------|------|
| Seedance 2.0 Fast | CGI, animations, product shots, physics | ~$0.05/sec |
| Kling 3.0 | Doctor avatars, talking head, lip sync | ~$0.10/sec |
| Flux Kontext | Start frame images for i2v | ~$0.04/image |

## Requirements

- `REPLICATE_API_TOKEN` in `.env`
- Python 3.10+
- ffmpeg installed
