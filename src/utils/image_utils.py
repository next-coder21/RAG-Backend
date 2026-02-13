import os
import base64
import io
from PIL import Image

def process_and_save_logo(base64_data, client_id, base_storage_path):
    """
    Decodes base64 image, compresses it to ~100KB, and saves it to the client's storage.
    Returns the relative path to the saved logo.
    """
    try:
        if not base64_data:
            return None
            
        # 1. Handle base64 header (e.g., "data:image/png;base64,")
        if "," in base64_data:
            base64_data = base64_data.split(",")[1]
            
        # 2. Decode the image
        img_data = base64.b64decode(base64_data)
        img = Image.open(io.BytesIO(img_data))
        
        # 3. Convert to RGB if necessary (e.g., if PNG has alpha)
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
            
        # 4. Define paths
        client_dir = os.path.join(base_storage_path, client_id)
        branding_dir = os.path.join(client_dir, "branding")
        os.makedirs(branding_dir, exist_ok=True)
        
        filename = f"logo_{client_id}.jpg"
        filepath = os.path.join(branding_dir, filename)
        
        # 5. Compress to ~100KB
        # We start with quality=85 and reduce if size is too big
        quality = 85
        while quality > 20:
            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=quality, optimize=True)
            if buffer.tell() <= 100 * 1024: # 100KB
                break
            quality -= 10
            
        # 6. Save final file
        with open(filepath, "wb") as f:
            f.write(buffer.getvalue())
            
        # Return the relative path for the frontend (e.g., "client_id/branding/logo_client_id.jpg")
        return f"{client_id}/branding/{filename}"
        
    except Exception as e:
        print(f"⚠️ Error processing logo for client {client_id}: {e}")
        return None
