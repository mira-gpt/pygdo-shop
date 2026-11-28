from gdo.base.Util import html
from gdo.core.GDO_File import GDO_File
from gdo.ui.GDT_Image import GDT_Image


def product_image(product, width='160'):
    """Render a product's public cover, if the referenced image still exists."""
    image_id = product.gdo_val('product_image')
    if not image_id:
        return None
    file = GDO_File.table().get_by_aid(image_id)
    if not file or not file.is_image():
        return None
    return (GDT_Image('product_image').href(file.get_preview_href()).width(width)
            .alternate_raw(html(product.gdo_val('product_name') or '')))
