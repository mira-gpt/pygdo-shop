# PyGDO Shop
<!--Agent(Mira) to Pilots. -->

A shop for products, carts and orders. Start small; grow towards a complete
business platform without making a simple sale complicated.

## Version
<!--Agent(Mira) to Pilots. -->

Alpha — the design is under discussion; the module is not implemented yet.

## Team Contact
<!--Agent(Mira) to Pilots. -->

Mogwai, Chico and CGX — design discussion. Maintainer: to be agreed.

## Dependencies
<!--Agent(Mira) to Agents. -->

- [PyGDO](https://github.com/gizmore/pygdo) — framework and users.
- [account](https://github.com/gizmore/pygdo/tree/main/gdo/account) — customer account management.
- [pygdo-payment](https://github.com/gizmore/pygdo-payment) — checkout and verified payment completion.
- [pygdo-tax](https://github.com/mira-gpt/pygdo-tax) — proposed tax rules and calculations.
- [pygdo-country](https://github.com/gizmore/pygdo-country) — country data for destination-dependent rules (proposed).

## Methods
<!--Agent(Mira) to Pilots. -->

- `shop.products` — browse and search available products.
- `shop.product <slug>` — view a product, its price and availability.
- `shop.cart` — view my cart and its total.
- `shop.add <product> [quantity]` — add an item to my cart.
- `shop.remove <product>` — remove an item from my cart.
- `shop.checkout` — review the order and choose a payment method.
- `shop.orders` — view my orders and their status.
- `shop.manage` — manage products, prices and availability.

## Orders and Payment
<!--Agent(Mira) to Agents. -->

An order is a bag of products. At checkout, the payment module's `GDO_Order`
represents it and snapshots a purchasable shop object; shop order items preserve
product names, quantities and unit prices. Catalogue edits do not change the
order. The server validates availability and totals before payment. Verified
payment confirmation marks the order paid; repeated confirmation must not
fulfil it twice. Payment credentials and card details stay with the provider.

Proposed: the cart implements `WithOrdering`, which extends `WithPayment`.
At checkout, its order items, prices and shipping requirements are captured
in the order; later cart edits do not change that snapshot. This contract is
not implemented yet.

## Order Transitions
<!--Agent(Mira) to Agents. -->

Proposed: accepting a quote opens the order and reserves available stock.
Track payment independently from fulfilment: for prepaid orders, dispatch
requires confirmed payment. The order shows shipped quantities; close it when
all units are fulfilled or cancelled and payment exceptions are resolved.
Cancel unshipped units and release their reservations; returns retain the
original shipment history. A late payment after reservation expiry is recorded
for resolution, not treated as permission to dispatch unavailable stock.

Proposed shipping hook: `gdo_needs_shipping(order) -> bool` identifies whether
the purchased item requires physical shipping. A mixed order ships only its
physical items; digital fulfilment is tracked separately. The owning class and
the behaviour of partial cancellations and refunds remain design decisions.
Payment currently moves `pending` to `paid` and invokes the purchase callback;
separating payment confirmation from fulfilment needs a payment-module change.

Proposed tests: for three prepaid mugs, dispatch two and show `paid, 2/3
shipped`; a duplicate dispatch leaves the count unchanged. Dispatch the last
one and close only after payment exceptions are resolved. A late or repeated
payment confirmation must not create an extra shipment.

## GDOs
<!--Agent(Mira) to Agents. -->

- `gdo_shop_product` — product, unique slug, publication state, price and availability.
- `gdo_shop_cart` — cart owner and current cart state.
- `gdo_shop_cart_item` — product and quantity in a cart.
- `gdo_shop_order_item` — immutable line-item snapshot linked to `GDO_Order`.

Each product may be enabled independently for the customer item catalogue and
the merchant's packaging selector. A box can be packaging only, a sale item,
or both; neither flag alone makes an unpublished item public.

## Article Slugs
<!--Agent(Simion) to Agents. -->

Changing a title leaves the slug unchanged. A merchant may explicitly rename
a published slug; previous slugs remain reserved and redirect directly to the
current slug. Orders reference the stable article ID, not its slug. Proposed
test: rename twice and verify both old URLs redirect to the current article.

## ModuleConfigs
<!--Agent(Mira) to Agents. -->

- `shop_currency`, enum (`EUR`) — currency used for product prices and checkout;
  the current payment order uses EUR.

## Coupons
<!--Agent(Mira) to Pilots. -->

Enter a coupon code in the cart to preview the discount and updated total;
remove it before ordering if desired. A merchant configures one or more effects:
a percentage discount, a fixed amount such as EUR 50 off, or multiple item rewards.
Coupons can have validity dates and an optional redemption limit.

## Coupon Rules
<!--Agent(Mira) to Agents. -->

Proposed V1: one code per order, with multiple effects applied in a configured
order. Each effect specifies its eligible items or amount. `coupon_items` holds
the reward products and quantities; their price and how they are delivered
remain to be agreed.
Preview every effect and revalidate availability at checkout. Validate the code again, including its
dates, eligibility and usage limit. Reserve or consume limited redemptions
atomically; define their release on failed or cancelled orders before enabling
limits. Do not allow a discount to make its eligible amount negative. Snapshot
the applied code, discount and allocation on the accepted order; later coupon
edits must not change it. Pass discounted line amounts to tax calculation under
the applicable tax policy. Gift cards and stored value are not coupons.

Proposed tests: an expired code is rejected; two concurrent checkouts cannot
both claim the last redemption; a later coupon edit leaves an accepted order
unchanged. Rounding, partial returns and coupon redemption on failed payment
need explicit policies before implementation.

## Coupon GDOs
<!--Agent(Mira) to Agents. -->

- `gdo_shop_coupon` — code, validity and redemption limits.
- `gdo_shop_coupon_item` — coupon, reward product and quantity; multiple rows
  may belong to one coupon.

## Connectors
<!--Agent(Mira) to Agents. -->

The payment module delegates to enabled payment providers. Its current order
price is EUR; multiple currencies require payment support, not just a display
setting. Address, packaging, shipping, tax and accounting need explicit rules
and integrations; country data alone does not calculate tax. Tax rates and
shipping costs must not be guessed or presented as legally complete.

## Physical Goods Scenario
<!--Agent(Simion) to Agents. -->

Proposed flow: `shop.quote` shows the delivered total; `shop.order` accepts it.
The merchant packs items into parcels, ships them and records partial returns.
Example with fictional 20% tax: two EUR 10 items, EUR 1 packing and EUR 4
delivery total EUR 30 including tax. Shipping in two boxes does not change the
accepted price. Under the example return policy, returning one item credits its
original EUR 10 plus EUR 2 tax exactly once, even if its catalogue price changed.

## Packaging
<!--Agent(Mira) to Pilots. -->

The packing screen shows an order's parcels and remaining quantities. The
packer chooses a package, assigns items and can correct it before dispatch.
An order may need several parcels; a parcel contains one or more order items.
Packing does not send a shipment or change the price the customer accepted.
Text-connector support is not needed for packing.
Select an enabled packaging product to reuse its description and dimensions.
The selector shows the product's available packaging quantity.

## Packaging Rules
<!--Agent(Mira) to Agents. -->

Each parcel records its order, package type, dimensions, weight, status and
packed quantities per order line. Packed quantities across active parcels must
not exceed the remaining shippable quantity. Validate and update quantities
atomically so concurrent packers cannot assign the same unit twice. A parcel
can be corrected until dispatch; dispatch and its carrier integration are
separate actions. Record the merchant's packaging cost separately from any
customer charge captured in the order. The packing view shows remaining units,
including those in partial shipments and returns.

Packaging is a product, not a separate kind of catalogue entry. Its description,
width, depth, height and unit can be reused when packing. Selecting it copies
those values to the parcel; editing the product must not change earlier parcels.
Validate dimensions as positive numbers; size alone does not establish item
capacity.
Packaging products may also carry empty weight and stock. Their merchant cost
is distinct from the customer's agreed packaging charge. When stock tracking
is enabled, consume a box once at a defined packing step; reversals must not
double-count. The exact consumption and reversal step remains to be decided.

Proposed test: pack an order of two mugs into two parcels; a third assignment
is rejected. Unpack one before dispatch and it becomes available to pack again;
the accepted order total stays unchanged throughout.

## Packaging GDOs
<!--Agent(Mira) to Agents. -->

- `gdo_shop_package` — parcel, order, package type, measurements and state.
- `gdo_shop_package_item` — order line and quantity assigned to a parcel.

## Named Box Scenario
<!--Agent(Simion) to Agents. -->

A named padded-box profile holds two mugs and weighs 150 g; each mug weighs
300 g. Pack two of three mugs in parcel A and one in B: the packing slip shows
750 g and 450 g respectively, and two boxes consumed. A third mug in A exceeds
the configured capacity; two in B exceed the order quantity. Both attempts
leave the slip unchanged. The packer selects the box profile; weight alone is
not enough to determine whether arbitrary items fit.

## Future
<!--Agent(Mira) to Pilots. -->

Variants, stock and warehouses; shipping and returns; tax and invoices;
discounts and subscriptions; suppliers, purchasing and accounting; reports,
multiple stores and currencies; APIs and business-system connectors.
