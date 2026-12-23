"""Picture sheets: PNG files on which the model reads pages (*_read_*) and reviews its readings (*_review_*)."""

import glob
import os

from PIL import Image, ImageDraw, ImageFont

from examprep.core.images import save_image

LAYOUT = {1: (1, 1), 2: (1, 2), 4: (2, 2)}  # tiles per sheet -> (columns, rows)
GAP = 6


def sheet_font(size):
    """Pillow's built-in font at a size (one fixed size in old versions)."""
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # old Pillow: one fixed size
        return ImageFont.load_default()


def captioned(img, text):
    """Copy of the image with `text` boxed in its top-left corner."""
    img = img.copy()
    draw = ImageDraw.Draw(img)
    font = sheet_font(max(14, img.height // 18))
    box = draw.textbbox((6, 4), text, font=font)
    draw.rectangle((box[0] - 4, box[1] - 2, box[2] + 4, box[3] + 2), fill='white', outline='#C00000')
    draw.text((6, 4), text, fill='#C00000', font=font)
    return img


def write_sheets(tiles, folder, prefix, per_sheet):
    """Tile [(page, image)] into folder/prefix_001.png ...; earlier sheets with this prefix are removed. Returns [(path,
    [pages])]."""
    cols = LAYOUT[per_sheet][0]
    os.makedirs(folder, exist_ok=True)
    for old in glob.glob(os.path.join(folder, f'{prefix}_*.png')):
        os.remove(old)
    made = []
    for start in range(0, len(tiles), per_sheet):
        group = tiles[start : start + per_sheet]
        w, h = max(t.width for _, t in group), max(t.height for _, t in group)
        used_cols, used_rows = min(cols, len(group)), -(-len(group) // cols)  # no empty tiles on a short last sheet
        sheet = Image.new(
            'RGB', (used_cols * w + (used_cols - 1) * GAP, used_rows * h + (used_rows - 1) * GAP), '#808080'
        )
        for k, (_, tile) in enumerate(group):
            sheet.paste(tile, ((k % cols) * (w + GAP), (k // cols) * (h + GAP)))
        path = os.path.join(folder, f'{prefix}_{start // per_sheet + 1:03d}.png')
        save_image(sheet, path)
        made.append((path, [n for n, _ in group]))
    return made
