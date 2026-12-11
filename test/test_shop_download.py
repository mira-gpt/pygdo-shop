import json
import unittest
from unittest.mock import Mock, patch

from gdo.downloads.GDO_Download import GDO_Download
from gdo.downloads.GDO_DownloadToken import GDO_DownloadToken
from gdo.shop.ShopDownload import ShopDownload
from gdo.shop.module_shop import module_shop


class ShopDownloadTest(unittest.TestCase):
    def test_provision_inserts_one_download_without_a_public_upload(self):
        product = Mock(get_id=Mock(return_value='24'), is_persisted=Mock(return_value=True))
        product.gdo_val.side_effect = {'product_needs_shipping': '0', 'product_price': '1.00'}.get
        product.gdo_value.return_value = None
        with (patch('gdo.shop.ShopDownload.module_enabled', return_value=True),
              patch.object(GDO_Download, 'private_path'),
              patch.object(GDO_Download, 'table') as table):
            saved = table.return_value.blank.return_value.insert.return_value
            saved.get_id.return_value = '51'
            saved.gdo_val.return_value = 'mira-inside.svg'
            table.return_value.get_by_vals.side_effect = [None, saved]
            for _ in range(2):
                self.assertIs(saved, ShopDownload.provision(product, 'mira-inside.svg', 'Title', 'Description'))
        table.return_value.blank.assert_called_once_with({
            'dl_shop_product': '24', 'dl_title': 'Title', 'dl_description': 'Description',
            'dl_price': '1.00', 'dl_private_file': 'mira-inside.svg',
        })
        self.assertEqual({'action': 'shop_download', 'download': 51},
                         json.loads(product.save_val.call_args.args[1]))
        self.assertIn('downloads', module_shop().gdo_friendencies())

    def test_only_matching_live_order_grants_a_paid_token_once(self):
        order = Mock(payment_environment=Mock(return_value='live'), gdo_val=Mock(return_value='7'))
        line = Mock(gdo_val=Mock(side_effect={'order_item_product': '24', 'order_item_shipping': '0'}.get))
        download = Mock(get_id=Mock(return_value='51'), gdo_val=Mock(return_value='24'))
        config = {'action': 'shop_download', 'download': 51}
        with (patch.object(ShopDownload, 'get_download', return_value=download) as lookup,
              patch.object(GDO_DownloadToken, 'table') as table):
            order.payment_environment.return_value = 'sandbox'
            ShopDownload.execute_paid(order, line, config)
            table.assert_not_called()
            lookup.assert_not_called()
            order.payment_environment.return_value = 'live'
            table.return_value.get_by_vals.side_effect = [None, Mock()]
            ShopDownload.execute_paid(order, line, config)
            ShopDownload.execute_paid(order, line, config)
            lookup.assert_called_with(51, lock=True)
            table.return_value.blank.assert_called_once_with({'dlt_user': '7', 'dlt_download': '51', 'dlt_paid': '1'})
            table.return_value.blank.return_value.insert.assert_called_once_with()
            download.gdo_val.return_value = '25'
            with self.assertRaises(ValueError):
                ShopDownload.execute_paid(order, line, config)
