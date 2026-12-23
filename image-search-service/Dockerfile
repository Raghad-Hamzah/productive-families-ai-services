FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV TORCH_HOME=/root/.cache/torch
ENV CLIP_CACHE_DIR=/root/.cache/clip

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

RUN python -c "import os, urllib.request; from torchvision.models import ConvNeXt_Tiny_Weights; ConvNeXt_Tiny_Weights.DEFAULT.get_state_dict(progress=True); os.makedirs('/root/.cache/clip', exist_ok=True); urllib.request.urlretrieve('https://openaipublic.azureedge.net/clip/models/5806e77cd80f8b59890b7e101eabd078d9fb84e6937f9e85e4ecb61988df416f/ViT-B-16.pt', '/root/.cache/clip/ViT-B-16.pt')"

COPY . .

EXPOSE 5000

CMD ["python", "app.py"]
