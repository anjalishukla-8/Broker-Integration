from apps.broker_gateway.gateways.angel_one_gateway import AngelOneGateway
from apps.broker_gateway.gateways.symphony_gateway import SymphonyGateway
from apps.broker_gateway.gateways.zerodha_gateway import ZerodhaGateway
from apps.broker_gateway.gateways.motilal_oswal_gateway import MotilalOswalGateway
from apps.broker_gateway.gateways.nuvama_wealth_gateway import NuvamaWealthGateway
from apps.broker_gateway.gateways.iifl_broker_gateway import IIFLBrokerGateway

BROKER_MAP = {
    'ANGELONE': AngelOneGateway,
    'SYMPHONY' : SymphonyGateway,
    'ZERODHA': ZerodhaGateway,
    'MOTILALOSWAL': MotilalOswalGateway,
    'NUVAMAWEALTH': NuvamaWealthGateway,
    'IIFLBROKERS': IIFLBrokerGateway,

}
print("BROKER MAPPING CONSTANTS", BROKER_MAP)

def get_broker_gateway(broker_name):
    print("BROKER NAME", broker_name)
    gateway_class = BROKER_MAP.get(broker_name.upper())
    if not gateway_class:
        raise ValueError(f"No adapter found for broker: {broker_name}")
    print("GATEWAY CLASS", gateway_class)
    return gateway_class
