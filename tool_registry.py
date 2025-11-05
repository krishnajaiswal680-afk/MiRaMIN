#tool_registry.py

TOOLS = {
    "get_flight_basic_info": {
        "args": ["carrier", "flight_number", "date_of_origin"],
        "desc": "Fetch basic flight information including carrier, flight number, stations, scheduled times, and flight status.",
    },
    "get_equipment_info": {
        "args": ["carrier", "flight_number", "date_of_origin"],
        "desc": "Get aircraft equipment details: aircraft type, tail number (registration), and configuration.",
    },
    "get_operation_times": {
        "args": ["carrier", "flight_number", "date_of_origin"],
        "desc": "Return estimated and actual operation times: takeoff, landing, departure, arrival, and block times.",
    },
    "get_fuel_summary": {
        "args": ["carrier", "flight_number", "date_of_origin"],
        "desc": "Retrieve fuel summary including planned vs actual fuel consumption for the flight.",
    },
    "get_delay_summary": {
        "args": ["carrier", "flight_number", "date_of_origin"],
        "desc": "Get delay information including delay reasons, durations, and total delay time.",
    },
    "health_check": {
        "args": [],
        "desc": "Check the health status of the MCP server and database connection.",
    },
    "raw_mongodb_query": {
        "args": ["query_json", "limit"],
        "desc": "Run a raw MongoDB query (JSON format) for debugging purposes.",
    },

    "convert_utc_to_local_time": {
    "args": ["utc_time_str", "timezone_str"],
    "desc": "Convert a UTC datetime string (utc_time_str) to local time by adding +5 hours 30 minutes (IST offset). The timezone_str is optional and defaults to 'Asia/Kolkata'.",
},
}











# # tool_registry.py

# TOOLS = {
#     "get_flight_basic_info": {
#         "args": ["carrier", "flight_number", "date_of_origin"],
#         "desc": "Fetch basic flight information including carrier, flight number, stations, scheduled times, and flight status.",
#     },
#     "get_equipment_info": {
#         "args": ["carrier", "flight_number", "date_of_origin"],
#         "desc": "Get aircraft equipment details: aircraft type, tail number (registration), and configuration.",
#     },
#     "get_operation_times": {
#         "args": ["carrier", "flight_number", "date_of_origin"],
#         "desc": "Return estimated and actual operation times: takeoff, landing, departure, arrival, and block times.",
#     },
#     "get_fuel_summary": {
#         "args": ["carrier", "flight_number", "date_of_origin"],
#         "desc": "Retrieve fuel summary including planned vs actual fuel consumption for the flight.",
#     },
#     "get_delay_summary": {
#         "args": ["carrier", "flight_number", "date_of_origin"],
#         "desc": "Get delay information including delay reasons, durations, and total delay time.",
#     },
#     "get_passenger_info": {
#         "args": ["carrier", "flight_number", "date_of_origin"],
#         "desc": "Get passenger count and connection information for the flight.",
#     },
#     "get_crew_info": {
#         "args": ["carrier", "flight_number", "date_of_origin"],
#         "desc": "Get crew connections and details for the flight.",
#     },
#     "health_check": {
#         "args": [],
#         "desc": "Check the health status of the MCP server and database connection.",
#     },
#     "convert_utc_to_local_time": {
#         "args": ["utc_time_str", "timezone_str"],
#         "desc": "Convert UTC time to local timezone (e.g., '2024-06-23 13:25' to 'Asia/Kolkata').",
#     },
#     "raw_mongodb_query": {
#         "args": ["query_json", "limit"],
#         "desc": "Run a raw MongoDB query (JSON format) for debugging purposes.",
#     },
# }
