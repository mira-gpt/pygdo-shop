import json

from gdo.base.Util import module_enabled


class ShopDownload:
    """Provision a managed download and redeem it on verified live capture."""

    ACTION = 'shop_download'

    @classmethod
    def provision(cls, product, filename, title, description):
        if not module_enabled('downloads'):
            return None
        from gdo.downloads.GDO_Download import GDO_Download

        GDO_Download.private_path(filename)
        if not product.is_persisted() or product.gdo_val('product_needs_shipping') != '0':
            raise ValueError('A saved digital product is required for a shop download')
        identity = {'dl_shop_product': product.get_id()}
        table = GDO_Download.table()
        if not (download := table.get_by_vals(identity)):
            download = table.blank({
                **identity, 'dl_title': title, 'dl_description': description,
                'dl_price': product.gdo_val('product_price'), 'dl_private_file': filename,
            }).insert()
        elif download.gdo_val('dl_private_file') != filename:
            raise ValueError('Shop product is linked to a different file')
        config = {'action': cls.ACTION, 'download': int(download.get_id())}
        if product.gdo_value('prod_after_paid') != config:
            product.save_val('prod_after_paid', json.dumps(config))
        return download

    @classmethod
    def prepare(cls, config, quantity=None):
        if (set(config) != {'action', 'download'} or config['action'] != cls.ACTION
                or type(config['download']) is not int or config['download'] < 1
                or (quantity is not None and quantity < 1)):
            raise ValueError('Invalid shop download action')
        download = cls.get_download(config['download'])
        if not download or download.gdo_val('dl_shop_product') is None:
            raise ValueError('Shop download is unavailable')
        download.private_path(download.gdo_val('dl_private_file'))
        return config

    @staticmethod
    def get_download(download_id, lock=False):
        if not module_enabled('downloads'):
            raise ValueError('Downloads is unavailable')
        from gdo.downloads.GDO_Download import GDO_Download
        query = GDO_Download.table().select().where(f'dl_id={int(download_id)}').first().nocache()
        if lock:
            query.for_update()
        return query.exec().fetch_object()

    @classmethod
    def execute_paid(cls, order, line, config):
        if order.payment_environment() != 'live':
            return
        download = cls.get_download(config['download'], lock=True)
        if (not download or download.gdo_val('dl_shop_product') != line.gdo_val('order_item_product')
                or line.gdo_val('order_item_shipping') != '0'):
            raise ValueError('Paid order line does not match the download')
        from gdo.downloads.GDO_DownloadToken import GDO_DownloadToken

        identity = {'dlt_user': order.gdo_val('order_user'), 'dlt_download': download.get_id()}
        paid = {**identity, 'dlt_paid': '1'}
        table = GDO_DownloadToken.table()
        if not table.get_by_vals(paid):
            table.blank(paid).insert()
