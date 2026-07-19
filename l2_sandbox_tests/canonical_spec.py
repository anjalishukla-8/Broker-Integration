CANONICAL_SPEC = """
6 required methods:
  1. authenticate() -> str
  2. place_order(order) -> OrderResponse
  3. modify_order(broker_order_id, price, quantity, order_type) -> OrderResponse
  4. cancel_order(broker_order_id) -> bool
  5. get_positions(client_id) -> list[Position]
  6. get_balance(client_id) -> Balance

Enums:
  - Exchange:    NSE_CM=1, NSE_FO=2, NSE_CD=3, BSE_CM=11, BSE_FO=12, MCX_FO=51
  - OrderType:   MARKET=1, LIMIT=2, STOP_MARKET=4, STOP_LIMIT=8
  - OrderSide:   BUY=49, SELL=50
  - ProductType: MIS=1, NRML=2, CNC=4
"""