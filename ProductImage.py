from gdo.base.Util import html
from gdo.base.Trans import t
from gdo.base.util.href import href
from gdo.core.GDO_File import GDO_File
from gdo.ui.GDT_Image import GDT_Image


def product_image(product, width='256', zoom=False):
    """Render a product's public cover, if the referenced image still exists."""
    image_id = product.gdo_val('product_image')
    if not image_id:
        return None
    file = GDO_File.table().get_by_aid(image_id)
    if not file or not file.is_image():
        return None
    image = (GDT_Image('product_image').href(href('shop', 'thumbnail', positional=(product.get_id(),)))
             .width(width).height(width).alternate_raw(html(product.gdo_val('product_name') or '')))
    if zoom:
        image.attr('data-shop-full-image', file.get_preview_href()).attr('data-shop-close-label', t('shop_close_image'))
        image.attr('tabindex', '0').attr('role', 'button')
    return image
