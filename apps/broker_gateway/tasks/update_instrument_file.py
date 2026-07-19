from celery import shared_task
from datetime import datetime, date, timedelta
import gzip
from io import BytesIO, StringIO
import pandas as pd
import urllib
import requests
import shutil
import traceback
import zipfile

from ..models import InstrumentMasterModel

from apps.broker_gateway.broker_constants import nse_bhav_copy_file_path, bse_bhav_copy_file_path, \
    nfo_bhav_copy_file_path, angel_one_instrument_master_file_path, nuvama_wealth_instrument_master_file_path, \
    zerodha_instrument_master_file_path, infinn_instrument_master_file_path

from django.db import transaction

from apps.broker_gateway.utilities.trading_holidays import skip_if_holiday

@shared_task
@skip_if_holiday
def update_instrument_file():

    # Delete InstrumentMasterModel
    InstrumentMasterModel.objects.all().delete()

    # NSE BhavCopy File
    update_instrument_master_based_on_bhav_copy_nse()

    # BSE BhavCopy File
    update_instrument_master_based_on_bhav_copy_bse()

    # Zerodha
    update_zerodha_instrument_master()

    # NFO Derivative Contract File
    update_instrument_master_based_on_derivative_contract_nfo()

    # Angel One
    update_angel_one_instrument_master()

    # Edelweiss (Nuvama Wealth)
    update_nuvama_wealth_instrument_master()

    # Progressive (NOREN)
    UpdateProgressiveInstrumentFile()

def download_nse_file(url: str, output_filename: str = None, zip_extract_folder: str = None):
    """
    Downloads and processes a file from a given URL.
    - If it's a .gz file, it decompresses it.
    - If it's a .zip file, it extracts its contents.
    - Otherwise, it saves the file directly.

    Args:
        url (str): The full URL of the file to download.
        output_filename (str, optional): The desired name for the final output file.
                                         If None, the original filename is used.
    """
    # Basic validation for the URL format
    if not url.startswith(('http://', 'https://')):
        print("Error: Invalid URL. Please provide a full URL starting with 'http://' or 'https://'.")
        return

    # Derive the original filename from the end of the URL to determine file type
    original_filename = url.split('/')[-1]
    if not original_filename:
        print("Error: Could not determine a filename from the URL.")
        return

    # Headers to mimic a browser, which can help prevent getting blocked
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive"
    }

    try:
        print(f"\n-> Attempting to download: {original_filename}")
        # Use a context manager to handle the network request
        with requests.get(url, headers=headers, stream=True, timeout=30) as response:
            # Check for HTTP errors (e.g., 404 Not Found)
            response.raise_for_status()

            # --- File Handling Logic ---

            # Case 1: Handle .gz compressed files
            if original_filename.endswith('.gz'):
                extracted_filename = output_filename if output_filename else original_filename.rsplit('.', 1)[0]
                print(f"-> Gzip file detected. Extracting to '{extracted_filename}'...")
                # Decompress the streaming response content on the fly
                with gzip.open(response.raw, 'rb') as f_in:
                    with open(extracted_filename, 'wb') as f_out:
                        shutil.copyfileobj(f_in, f_out)
                print(f"-> Successfully downloaded and extracted '{extracted_filename}'.")

            # Case 2: Handle .zip archives
            elif original_filename.endswith('.zip'):
                print(f"-> Zip archive detected. Extracting contents...")
                # The content must be read into memory to be processed by zipfile
                # io.BytesIO treats the in-memory bytes as a file
                with zipfile.ZipFile(BytesIO(response.content)) as z:
                    z.extractall(zip_extract_folder)  # Extracts all files to the current directory
                    extracted_files = z.namelist()
                print(f"-> Successfully downloaded and extracted: {', '.join(extracted_files)}")
                if output_filename:
                    print(f"-> Note: The 'output filename' parameter is ignored for .zip archives as they can contain multiple files.")

            # Case 3: Handle all other file types (e.g., .csv, .pdf, etc.)
            else:
                save_as_filename = output_filename if output_filename else original_filename
                print(f"-> Standard file detected. Saving as '{save_as_filename}'...")
                with open(save_as_filename, 'wb') as f:
                    shutil.copyfileobj(response.raw, f)
                print(f"-> Successfully downloaded '{save_as_filename}'.")

        return True

    except requests.exceptions.HTTPError as http_err:
        print(f"[ERROR] HTTP Error: {http_err}")
        print("The file may not exist at that URL, or the server is down.")

        return False

    except requests.exceptions.ConnectionError as conn_err:
        print(f"[ERROR] Connection Error: {conn_err}")
        print("Could not connect to the server. Check your internet connection.")

        return False

    except requests.exceptions.Timeout as timeout_err:
        print(f"[ERROR] Timeout Error: {timeout_err}")
        print("The request timed out. The server might be slow to respond.")

        return False

    except Exception as e:
        print(f"[ERROR] An unexpected error occurred: {e}")

        return False

def update_instrument_master_based_on_bhav_copy_nse():

    current_date = date.today()

    while True:

        try:

            bhav_copy_date = current_date.strftime("%Y%m%d")

            output_filename = f"BhavCopy_NSE_CM_0_0_0_{bhav_copy_date}_F_0000.csv"

            base_url = f'https://nsearchives.nseindia.com/content/cm/{output_filename}.zip'

            status = download_nse_file(base_url, zip_extract_folder="apps/media/NSE_BhavCopyCM")

            shutil.copy(f"apps/media/NSE_BhavCopyCM/{output_filename}", nse_bhav_copy_file_path)

            if not status:
                current_date = current_date - timedelta(days=1)

                continue

            break

        except:

            print("Error in update_instrument_master_based_on_bhav_copy_nse")

            current_date = current_date - timedelta(days=1)

            continue

    try:
        
        bhav_copy = pd.read_csv(nse_bhav_copy_file_path)

        bhav_copy = bhav_copy[~bhav_copy["FinInstrmId"].isna()]

        bhav_copy["FinInstrmId"] = bhav_copy["FinInstrmId"].astype('int64')

        with transaction.atomic():

            for i, row in bhav_copy.iterrows():

                if i%500 == 0:
                    print(f"{i} -  {bhav_copy.shape[0]} - NSE BhavCopy")

                instrument_master_entry, create = InstrumentMasterModel.objects.get_or_create(
                    exchange = "NSE",
                    exchange_token = str(row['FinInstrmId']),
                    zerodha_segment = "NSE"
                )

                instrument_master_entry.exchange_trading_symbol = str(row["TckrSymb"])
                instrument_master_entry.eq_isin = str(row["ISIN"])

                instrument_master_entry.symbol = str(row["TckrSymb"])
                instrument_master_entry.instrument_type = str(row["Sgmt"])
                instrument_master_entry.strike_price = 0
                instrument_master_entry.option_type = "EQ"

                instrument_master_entry.expiry_date = date(2020, 1, 1)

                instrument_master_entry.save()

        return True

    except Exception as e:

        traceback.print_exc()

        return False

def update_instrument_master_based_on_bhav_copy_bse():
    
    try:

        PreviousDate = date.today() - timedelta(days=1)

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36"
        }

        while True:        

            response = requests.get(f"https://www.bseindia.com/download/BhavCopy/Equity/BhavCopy_BSE_CM_0_0_0_{PreviousDate.strftime('%Y%m%d')}_F_0000.CSV", headers=headers)

            if response.status_code == 404:
                
                PreviousDate = PreviousDate - timedelta(days=1)
                continue

            bhav_copy = pd.read_csv(StringIO(response.text))

            break

        bhav_copy.to_csv(bse_bhav_copy_file_path, index = False)

        with transaction.atomic():

            for i, row in bhav_copy.iterrows():

                if i%500 == 0:
                    print(f"{i} -  {bhav_copy.shape[0]} - BSE BhavCopy")

                instrument_master_entry, create = InstrumentMasterModel.objects.get_or_create(
                    exchange = "BSE",
                    exchange_token = str(row['FinInstrmId']),
                    zerodha_segment = "BSE"
                )

                instrument_master_entry.exchange_trading_symbol = str(row["TckrSymb"])
                instrument_master_entry.eq_isin = str(row["ISIN"])

                instrument_master_entry.symbol = str(row["TckrSymb"])
                instrument_master_entry.instrument_type = str(row["Sgmt"])
                instrument_master_entry.strike_price = 0
                instrument_master_entry.option_type = "EQ"
                instrument_master_entry.expiry_date = date(2020, 1, 1)

                instrument_master_entry.save()

        return True

    except Exception as e:

        traceback.print_exc()

        return False

def update_instrument_master_based_on_derivative_contract_nfo():

    current_date = date.today()

    while True:

        try:

            contract_date = current_date.strftime("%d%m%Y")

            output_filename = f"NSE_FO_contract_{contract_date}.csv"

            base_url = f'https://nsearchives.nseindia.com/content/fo/{output_filename}.gz'

            status = download_nse_file(base_url, nfo_bhav_copy_file_path)

            if not status:
                current_date = current_date - timedelta(days=1)

                continue

            break

        except:

            current_date = current_date - timedelta(days=1)

            continue

    try:
        
        bhav_copy = pd.read_csv(nfo_bhav_copy_file_path)

        bhav_copy = bhav_copy[(~pd.isna(bhav_copy["MaxTradQty"]))].reset_index(drop=True, inplace=False)

        bhav_copy.to_csv(nfo_bhav_copy_file_path, index = False)

        for i, row in bhav_copy.iterrows():

            if i%500 == 0:
                print(f"{i} -  {bhav_copy.shape[0]} - NFO BhavCopy")

            if row["StockNm"] == "":
                continue

            nfo_freeze_quantity = int(row["MaxTradQty"]) - 1

            try:

                instrument_master_entry = InstrumentMasterModel.objects.get(
                    exchange = "NFO",
                    exchange_token = str(row['FinInstrmId'])
                )

                instrument_master_entry.exchange_trading_symbol = str(row["StockNm"])

                instrument_master_entry.nfo_freeze_quantity = nfo_freeze_quantity

                instrument_master_entry.save()

            except:
                print(f"{row['FinInstrmId']} | NFO | {row['StockNm']} Not Found in InstrumentMasterModel")
                continue

        return True

    except Exception as e:

        traceback.print_exc()

        return False

def update_angel_one_instrument_master():

    try:
        
        response = requests.get('https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json')

        instrument_master_file = response.json()

        instrument_master_file = pd.json_normalize(instrument_master_file)

        instrument_master_file = instrument_master_file[instrument_master_file['exch_seg'].isin(['BSE', 'NSE', 'NFO'])]

        instrument_master_file = instrument_master_file[pd.to_numeric(instrument_master_file['token'], errors='coerce').notnull()]

        instrument_master_file.to_csv(angel_one_instrument_master_file_path, index = False)

        instrument_master_file.reset_index(drop = True, inplace = True)

        with transaction.atomic():

            for i, row in instrument_master_file.iterrows():

                if i%500 == 0:
                    print(f'{i} -  {instrument_master_file.shape[0]} - Angel One Instrument Master')

                try:
                    instrument_master_entry = InstrumentMasterModel.objects.get(
                        exchange = row['exch_seg'],
                        exchange_token = str(row['token'])
                    )

                    instrument_master_entry.angel_one_trading_symbol = str(row['symbol'])

                    instrument_master_entry.save()

                except Exception as e:

                    print(f"{row['exch_seg']}_{row['token']} | {row['symbol']} Not Found in InstrumentMasterModel")
                    continue

    except Exception as e:
        
        traceback.print_exc()

        return False

def update_nuvama_wealth_instrument_master():
    
    try:
        
        url = 'https://nc.nuvamawealth.com/app/toccontracts/instruments.zip'

        urllib.request.urlretrieve(url, 'instruments.zip')

        with zipfile.ZipFile('instruments.zip', 'r') as zip_ref:
            zip_ref.extractall('instruments')

        instrument_master_file = pd.read_csv('instruments/instruments.csv', index_col = False, on_bad_lines = 'skip')

        instrument_master_file = instrument_master_file[instrument_master_file['exchange'].isin(['BSE', 'NSE', 'NFO'])]

        instrument_master_file.to_csv(nuvama_wealth_instrument_master_file_path, index = False)

        # Saving ISIN for [BSE, NSE]
        instrument_master_file = instrument_master_file[instrument_master_file['exchange'].isin(['BSE', 'NSE'])]

        instrument_master_file.reset_index(drop = True, inplace = True)

        with transaction.atomic():

            for i, row in instrument_master_file.iterrows():

                if i%500 == 0:
                    print(f'{i} -  {instrument_master_file.shape[0]} - Nuvama Wealth Instrument Master')

                try:

                    ExchangeToken = row['exchangetoken'].split('_')[0]

                    instrument_master_entry = InstrumentMasterModel.objects.get(
                        exchange = row['exchange'],
                        exchange_token = str(ExchangeToken),
                        zerodha_segment = str(row['exchange'])
                    )

                    instrument_master_entry.eq_isin = str(row['isin'])

                    instrument_master_entry.save()

                except Exception as e:

                    print(f"{row['exchangetoken']} | {row['symbolname']} Not Found in InstrumentMasterModel | {e}")
                    continue

        return True

    except Exception as e:

        traceback.print_exc()

        return False

def update_zerodha_instrument_master():
    
    try:

        instrument_master_file = pd.read_csv('https://api.kite.trade/instruments')

        # Filter for Exchange == 'BSE' or 'NSE' or 'NFO'
        instrument_master_file = instrument_master_file[instrument_master_file['exchange'].isin(['BSE', 'NSE','NFO'])]

        instrument_master_file.to_csv(zerodha_instrument_master_file_path, index = False)

        instrument_master_file.reset_index(drop = True, inplace = True)

        with transaction.atomic():

            for i, row in instrument_master_file.iterrows():

                if i%500 == 0:
                    print(f'{i} -  {instrument_master_file.shape[0]} - Zerodha Instrument Master')

                try:

                    instrument_master_entry, create = InstrumentMasterModel.objects.get_or_create(
                        exchange = row['exchange'],
                        exchange_token = str(row['exchange_token']),
                        zerodha_segment = str(row['segment'])
                    )

                    instrument_master_entry.lot_size = int(row['lot_size'])

                    instrument_master_entry.exchange_trading_symbol = str(row['tradingsymbol'])

                    instrument_master_entry.zerodha_instrument_token = str(row['instrument_token'])
                    instrument_master_entry.zerodha_trading_symbol = str(row['tradingsymbol'])

                    if row['exchange'] == "NFO":
                        instrument_master_entry.nfo_freeze_quantity = int(row['lot_size'])
                        
                        instrument_master_entry.symbol = str(row["name"])
                        instrument_master_entry.instrument_type = "FO"
                        instrument_master_entry.strike_price = int(row["strike"])
                        instrument_master_entry.option_type = row["instrument_type"]
                        instrument_master_entry.expiry_date = datetime.strptime(row["expiry"], "%Y-%m-%d").date()

                    else:
                        instrument_master_entry.symbol = instrument_master_entry.exchange_trading_symbol
                        instrument_master_entry.instrument_type = "EQ"
                        instrument_master_entry.strike_price = 0
                        instrument_master_entry.option_type = "EQ"
                        instrument_master_entry.expiry_date = date(2020, 1, 1)

                    instrument_master_entry.save()

                except Exception as e:

                    print(f"{row['exchange']}_{row['exchange_token']} | {row['tradingsymbol']} Error {e}")
                    continue

        return True

    except Exception as e:

        traceback.print_exc()

        return False


def update_progressive_instrument_master():

    import io, zipfile, requests
    import pandas as pd

    exchange_urls = {
        "NSE": "https://invest360web.progressiveshares.com/NSE_symbols.txt.zip",
        "BSE": "https://invest360web.progressiveshares.com/BSE_symbols.txt.zip",
        "NFO": "https://invest360web.progressiveshares.com/NFO_symbols.txt.zip",
    }

    headers = {"User-Agent": "Mozilla/5.0"}

    try:
        for exch, url in exchange_urls.items():

            response = requests.get(url, headers=headers, timeout=60)

            with zipfile.ZipFile(io.BytesIO(response.content)) as z:
                file_name = z.namelist()[0]
                df = pd.read_csv(z.open(file_name))

            # Need only 2 columns.
            df = df[["Token", "TradingSymbol"]].dropna()

            with transaction.atomic():

                for i, row in df.iterrows():

                    if i % 1000 == 0:
                        print(f"{i} - {df.shape[0]} - Progressive {exch}")

                    try:
                        instrument_master_entry = InstrumentMasterModel.objects.exclude(
                            zerodha_segment="INDICES"
                        ).get(
                            exchange = exch,
                            exchange_token = str(int(row["Token"]))
                        )

                        instrument_master_entry.progressive_trading_symbol = str(row["TradingSymbol"])

                        instrument_master_entry.save()

                    except Exception as e:
                        continue

        return True

    except Exception as e:
        traceback.print_exc()
        return False


def UpdateProgressiveInstrumentFile():
    # "https://api.infinn.in/NFO_symbols.txt.zip"
    # "https://api.infinn.in/MCX_symbols.txt.zip"
    # "https://api.infinn.in/CDS_symbols.txt.zip"
    # https://api.infinn.in/NSE_symbols.txt.zip
    # https://api.infinn.in/BSE_symbols.txt.zip

    try:

        NFO_InstrumentFile = pd.read_csv('https://api.infinn.in/NFO_symbols.txt.zip', compression='zip')

        NFO_InstrumentFile = NFO_InstrumentFile[
            ['Exchange', 'Token', 'LotSize', 'Symbol', 'TradingSymbol', 'Instrument', 'TickSize', 'Expiry',
             'OptionType', 'StrikePrice']]

        NSE_InstrumentFile = pd.read_csv('https://api.infinn.in/NSE_symbols.txt.zip', compression='zip')

        NSE_InstrumentFile = NSE_InstrumentFile[
            ['Exchange', 'Token', 'LotSize', 'Symbol', 'TradingSymbol', 'Instrument', 'TickSize']]

        NSE_InstrumentFile = NSE_InstrumentFile[NSE_InstrumentFile['Instrument'] == 'EQ']

        NSE_InstrumentFile['Expiry'] = [''] * len(NSE_InstrumentFile)
        NSE_InstrumentFile['OptionType'] = ['EQ'] * len(NSE_InstrumentFile)
        NSE_InstrumentFile['StrikePrice'] = [0] * len(NSE_InstrumentFile)

        InstrumentFile = pd.concat([NFO_InstrumentFile, NSE_InstrumentFile], axis=0)

        InstrumentFile.to_csv(infinn_instrument_master_file_path, index=False)

    except Exception as e:

        traceback.print_exc()

        return False

# update_instrument_file.delay()
