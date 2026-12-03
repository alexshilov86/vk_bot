import json,  gspread, os
from dotenv import load_dotenv
load_dotenv()

# открытие базы данных и базы регистрации
service_account_info_json = os.getenv('GSPREAD_SERVICE_ACCOUNT_JSON')
base_id =os.getenv('BASE_GOOGLE_TABLE_ID')
# log_base_id = os.getenv('BASE_LOG_GOOGLE_TABLE_ID')
vk_token = os.getenv("VK_TOKEN")
vk_group_id = int(os.getenv("GROUP_ID"))
service_account_info = json.loads(service_account_info_json)
gc = gspread.service_account_from_dict(service_account_info)

