# server.py
import os
import logging
import json
from typing import Optional, Any, Dict
from datetime import datetime
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
load_dotenv() 

from mcp.server.fastmcp import FastMCP

HOST = os.getenv("MCP_HOST", "127.0.0.1")
PORT = int(os.getenv("MCP_PORT", "8000"))
TRANSPORT = os.getenv("MCP_TRANSPORT", "streamable-http")

MONGODB_URL = os.getenv("MONGO_URI")
DATABASE_NAME = os.getenv("MONGO_DB")
COLLECTION_NAME = os.getenv("MONGO_COLLECTION")

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("flightops.mcp.server")

mcp = FastMCP("FlightOps MCP Server")

_mongo_client: Optional[AsyncIOMotorClient] = None
_db = None
_col = None

async def get_mongodb_client():
    """Initialize and return the global Motor client, DB and collection."""
    global _mongo_client, _db, _col
    if _mongo_client is None:
        logger.info("Connecting to MongoDB: %s", MONGODB_URL)
        _mongo_client = AsyncIOMotorClient(MONGODB_URL)
        _db = _mongo_client[DATABASE_NAME]
        _col = _db[COLLECTION_NAME]
    return _mongo_client, _db, _col

def normalize_flight_number(flight_number: Any) -> Optional[int]:
    """Convert flight_number to int. MongoDB stores it as int."""
    if flight_number is None or flight_number == "":
        return None
    if isinstance(flight_number, int):
        return flight_number
    try:
        return int(str(flight_number).strip())
    except (ValueError, TypeError):
        logger.warning(f"Could not normalize flight_number: {flight_number}")
        return None

def validate_date(date_str: str) -> Optional[str]:
    """
    Validate date_of_origin string. Accepts common formats.
    Returns normalized ISO date string YYYY-MM-DD if valid, else None.
    """
    if not date_str or date_str == "":
        return None
    
    # Handle common date formats
    formats = [
        "%Y-%m-%d",      # 2024-06-23
        "%d-%m-%Y",      # 23-06-2024
        "%Y/%m/%d",      # 2024/06/23
        "%d/%m/%Y",      # 23/06/2024
        "%B %d, %Y",     # June 23, 2024
        "%d %B %Y",      # 23 June 2024
        "%b %d, %Y",     # Jun 23, 2024
        "%d %b %Y"       # 23 Jun 2024
    ]
    
    for fmt in formats:
        try:
            dt = datetime.strptime(date_str, fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    
    logger.warning(f"Could not parse date: {date_str}")
    return None

def make_query(carrier: str, flight_number: Optional[int], date_of_origin: str) -> Dict:
    """
    Build MongoDB query matching the actual database schema.
    """
    query = {}
    
    # Add carrier if provided
    if carrier:
        query["flightLegState.carrier"] = carrier
    
    # Add flight number as integer (as stored in DB)
    if flight_number is not None:
        query["flightLegState.flightNumber"] = flight_number
    
    # Add date if provided
    if date_of_origin:
        query["flightLegState.dateOfOrigin"] = date_of_origin
    
    logger.info(f"Built query: {json.dumps(query)}")
    return query

def response_ok(data: Any) -> str:
    """Return JSON string for successful response."""
    return json.dumps({"ok": True, "data": data}, indent=2, default=str)

def response_error(msg: str, code: int = 400) -> str:
    """Return JSON string for error response."""
    return json.dumps({"ok": False, "error": {"message": msg, "code": code}}, indent=2)

async def _fetch_one_async(query: dict, projection: dict) -> str:          #  Point of concern
    """
    Consistent async DB fetch and error handling.
    Returns JSON string response.
    """
    try:
        _, _, col = await get_mongodb_client()
        logger.info(f"Executing query: {json.dumps(query)}")
        
        result = await col.find_one(query, projection)
        
        if not result:
            logger.warning(f"No document found for query: {json.dumps(query)}")
            return response_error("No matching document found.", code=404)
        
        # Remove _id and _class to keep output clean
        if "_id" in result:
            result.pop("_id")
        if "_class" in result:
            result.pop("_class")
        
        logger.info(f"Query successful")
        return response_ok(result)
    except Exception as exc:
        logger.exception("DB query failed")
        return response_error(f"DB query failed: {str(exc)}", code=500)

# --- MCP Tools ---

@mcp.tool()
async def health_check() -> str:
    """
    Simple health check for orchestrators and clients.
    Attempts a cheap DB ping.
    """
    try:
        _, _, col = await get_mongodb_client()
        doc = await col.find_one({}, {"_id": 1})
        return response_ok({"status": "ok", "db_connected": doc is not None})
    except Exception as e:
        logger.exception("Health check DB ping failed")
        return response_error("DB unreachable", code=503)

@mcp.tool()
async def get_flight_basic_info(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
    """
    Fetch basic flight information including carrier, flight number, date, stations, times, and status.
    
    Args:
        carrier: Airline carrier code (e.g., "6E", "AI")
        flight_number: Flight number as string (e.g., "215")
        date_of_origin: Date in YYYY-MM-DD format (e.g., "2024-06-23")
    """
    logger.info(f"get_flight_basic_info: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
    # Normalize inputs
    fn = normalize_flight_number(flight_number) if flight_number else None
    dob = validate_date(date_of_origin) if date_of_origin else None
    
    if date_of_origin and not dob:
        return response_error("Invalid date_of_origin format. Expected YYYY-MM-DD or common date formats", 400)
    
    query = make_query(carrier, fn, dob)
    
    # Project basic flight information
    projection = {
        "flightLegState.carrier": 1,
        "flightLegState.flightNumber": 1,
        "flightLegState.suffix": 1,
        "flightLegState.dateOfOrigin": 1,
        "flightLegState.seqNumber": 1,
        "flightLegState.startStation": 1,
        "flightLegState.endStation": 1,
        "flightLegState.startStationICAO": 1,
        "flightLegState.endStationICAO": 1,
        "flightLegState.scheduledStartTime": 1,
        "flightLegState.scheduledEndTime": 1,
        "flightLegState.flightStatus": 1,
        "flightLegState.operationalStatus": 1,
        "flightLegState.flightType": 1,
        "flightLegState.blockTimeSch": 1,
        "flightLegState.blockTimeActual": 1,
        "flightLegState.flightHoursActual": 1
    }
    
    return await _fetch_one_async(query, projection)

@mcp.tool()
async def get_operation_times(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
    """
    Return estimated and actual operation times for a flight including takeoff, landing, block times.
    
    Args:
        carrier: Airline carrier code
        flight_number: Flight number as string
        date_of_origin: Date in YYYY-MM-DD format
    """
    logger.info(f"get_operation_times: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
    fn = normalize_flight_number(flight_number) if flight_number else None
    dob = validate_date(date_of_origin) if date_of_origin else None
    
    if date_of_origin and not dob:
        return response_error("Invalid date format.", 400)
    
    query = make_query(carrier, fn, dob)
    
    projection = {
       
        "flightLegState.carrier": 1,
        "flightLegState.flightNumber": 1,
        "flightLegState.dateOfOrigin": 1,
        "flightLegState.startStation": 1,
        "flightLegState.endStation": 1,
        "flightLegState.scheduledStartTime": 1,
        "flightLegState.scheduledEndTime": 1,
        "flightLegState.operation.estimatedTimes": 1,
        "flightLegState.operation.actualTimes": 1,
        "flightLegState.taxiOutTime": 1,
        "flightLegState.taxiInTime": 1,
        "flightLegState.blockTimeSch": 1,
        "flightLegState.blockTimeActual": 1,
        "flightLegState.flightHoursActual": 1
    }
    
    return await _fetch_one_async(query, projection)

@mcp.tool()
async def get_equipment_info(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
    """
    Get aircraft equipment details including aircraft type, registration (tail number), and configuration.
    
    Args:
        carrier: Airline carrier code
        flight_number: Flight number as string
        date_of_origin: Date in YYYY-MM-DD format
    """
    logger.info(f"get_equipment_info: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
    fn = normalize_flight_number(flight_number) if flight_number else None
    dob = validate_date(date_of_origin) if date_of_origin else None
    
    query = make_query(carrier, fn, dob)
    
    projection = {
        
        "flightLegState.carrier": 1,
        "flightLegState.flightNumber": 1,
        "flightLegState.dateOfOrigin": 1,
        "flightLegState.equipment.plannedAircraftType": 1,
        "flightLegState.equipment.aircraft": 1,
        "flightLegState.equipment.aircraftConfiguration": 1,
        "flightLegState.equipment.aircraftRegistration": 1,
        "flightLegState.equipment.assignedAircraftTypeIATA": 1,
        "flightLegState.equipment.assignedAircraftTypeICAO": 1,
        "flightLegState.equipment.assignedAircraftTypeIndigo": 1,
        "flightLegState.equipment.assignedAircraftConfiguration": 1,
        "flightLegState.equipment.tailLock": 1,
        "flightLegState.equipment.onwardFlight": 1,
        "flightLegState.equipment.actualOnwardFlight": 1
    }
    
    return await _fetch_one_async(query, projection)

@mcp.tool()
async def get_delay_summary(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
    """
    Summarize delay reasons, durations, and total delay time for a specific flight.
    
    Args:
        carrier: Airline carrier code
        flight_number: Flight number as string
        date_of_origin: Date in YYYY-MM-DD format
    """
    logger.info(f"get_delay_summary: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
    fn = normalize_flight_number(flight_number) if flight_number else None
    dob = validate_date(date_of_origin) if date_of_origin else None
    
    query = make_query(carrier, fn, dob)
    
    projection = {
   
        "flightLegState.carrier": 1,
        "flightLegState.flightNumber": 1,
        "flightLegState.dateOfOrigin": 1,
        "flightLegState.startStation": 1,
        "flightLegState.endStation": 1,
        "flightLegState.scheduledStartTime": 1,
        "flightLegState.operation.actualTimes.offBlock": 1,
        "flightLegState.delays": 1
    }
    
    return await _fetch_one_async(query, projection)

@mcp.tool()
async def get_fuel_summary(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
    """
    Retrieve fuel summary including planned vs actual fuel for takeoff, landing, and total consumption.
    
    Args:
        carrier: Airline carrier code
        flight_number: Flight number as string
        date_of_origin: Date in YYYY-MM-DD format
    """
    logger.info(f"get_fuel_summary: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
    fn = normalize_flight_number(flight_number) if flight_number else None
    dob = validate_date(date_of_origin) if date_of_origin else None
    
    query = make_query(carrier, fn, dob)
    
    projection = {
       
        "flightLegState.carrier": 1,
        "flightLegState.flightNumber": 1,
        "flightLegState.dateOfOrigin": 1,
        "flightLegState.startStation": 1,
        "flightLegState.endStation": 1,
        "flightLegState.operation.fuel": 1,
        "flightLegState.operation.flightPlan.offBlockFuel": 1,
        "flightLegState.operation.flightPlan.takeoffFuel": 1,
        "flightLegState.operation.flightPlan.landingFuel": 1,
        "flightLegState.operation.flightPlan.holdFuel": 1
    }
    
    return await _fetch_one_async(query, projection)

@mcp.tool()
async def get_passenger_info(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
    """
    Get passenger count and connection information for the flight.
    
    Args:
        carrier: Airline carrier code
        flight_number: Flight number as string
        date_of_origin: Date in YYYY-MM-DD format
    """
    logger.info(f"get_passenger_info: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
    fn = normalize_flight_number(flight_number) if flight_number else None
    dob = validate_date(date_of_origin) if date_of_origin else None
    
    query = make_query(carrier, fn, dob)
    
    projection = {
        
        "flightLegState.carrier": 1,
        "flightLegState.flightNumber": 1,
        "flightLegState.dateOfOrigin": 1,
        "flightLegState.pax": 1
    }
    
    return await _fetch_one_async(query, projection)

@mcp.tool()
async def get_crew_info(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
    """
    Get crew connections and details for the flight.
    
    Args:
        carrier: Airline carrier code
        flight_number: Flight number as string
        date_of_origin: Date in YYYY-MM-DD format
    """
    logger.info(f"get_crew_info: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
    fn = normalize_flight_number(flight_number) if flight_number else None
    dob = validate_date(date_of_origin) if date_of_origin else None
    
    query = make_query(carrier, fn, dob)
    
    projection = {
        
        "flightLegState.carrier": 1,
        "flightLegState.flightNumber": 1,
        "flightLegState.dateOfOrigin": 1,
        "flightLegState.crewConnections": 1
    }
    
    return await _fetch_one_async(query, projection)

@mcp.tool()
async def raw_mongodb_query(query_json: str, limit: int = 10) -> str:
    """
    Execute a raw MongoDB query (stringified JSON) generated by the LLM or user.

    Supports only read/find operations — no write, delete, or aggregation commands.
    Automatically cleans and validates the input for safety.
    """

    def _safe_json_loads(text: str) -> dict:
        """Convert query string to JSON safely (handles single quotes and minor LLM mistakes)."""
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            try:
                fixed = text.replace("'", '"')
                return json.loads(fixed)
            except Exception as e:
                raise ValueError(f"Invalid JSON query: {e}")

    try:
        _, _, col = await get_mongodb_client()

       
        try:
            query = _safe_json_loads(query_json)
        except ValueError as e:
            return response_error(f"❌ Invalid JSON query. {str(e)}", 400)

       
        if not isinstance(query, dict):
            return response_error("❌ Query must be a JSON object.", 400)

        
        forbidden_ops = ["$where", "$out", "$merge", "$accumulator", "$function"]
        for key in query.keys():
            if key in forbidden_ops or key.startswith("$"):
                return response_error(f"❌ Operator '{key}' is not allowed.", 400)

        
        limit = min(max(1, int(limit)), 50)

        logger.info(f"Executing safe MongoDB query: {query} | limit={limit}")

        
        cursor = col.find(query).sort("flightLegState.dateOfOrigin", -1).limit(limit)
        docs = []
        async for doc in cursor:
            doc.pop("_id", None)
            doc.pop("_class", None)
            docs.append(doc)

       
        if not docs:
            return response_error("No documents found for the given query.", 404)

        return response_ok({"count": len(docs), "documents": docs})

    except Exception as exc:
        logger.exception("❌ raw_mongodb_query failed")
        return response_error(f"Raw MongoDB query failed: {str(exc)}", 500)
    



@mcp.tool()
async def convert_utc_to_local_time(utc_time_str: str, timezone_str: str = "Asia/Kolkata") -> str:
    """
    Convert a UTC datetime string to local time by adding +5 hours 30 minutes (IST offset).

    Args:
        utc_time_str: UTC datetime string in format 'YYYY-MM-DD HH:MM' or ISO 'YYYY-MM-DDTHH:MM:SS'
        timezone_str: Optional, defaults to 'Asia/Kolkata'

    Returns:
        JSON string with both UTC and manually converted local time.
    """
    try:
        from datetime import datetime, timedelta
        import json

        # --- Parse the UTC time safely ---
        try:
            if "T" in utc_time_str:
                utc_dt = datetime.fromisoformat(utc_time_str)
            else:
                utc_dt = datetime.strptime(utc_time_str, "%Y-%m-%d %H:%M")
        except Exception:
            return json.dumps({
                "ok": False,
                "error": {"message": "Invalid UTC time format. Expected 'YYYY-MM-DD HH:MM' or ISO format."}
            })

        # --- Manually add +5 hours 30 minutes ---
        local_dt = utc_dt + timedelta(hours=5, minutes=30)

        # --- Return valid JSON output ---
        return json.dumps({
            "ok": True,
            "data": {
                "utc_time": utc_dt.strftime("%Y-%m-%d %H:%M"),
                "local_time": local_dt.strftime("%Y-%m-%d %H:%M"),
                "offset_applied": "+05:30",
                "timezone": timezone_str
            }
        })

    except Exception as e:
        return json.dumps({
            "ok": False,
            "error": {"message": str(e)}
        })



# --- Run MCP Server ---
if __name__ == "__main__":
    logger.info("Starting FlightOps MCP Server on %s:%s (transport=%s)", HOST, PORT, TRANSPORT)
    logger.info("MongoDB URL: %s, Database: %s, Collection: %s", MONGODB_URL, DATABASE_NAME, COLLECTION_NAME)
    mcp.run(transport="streamable-http")




# ----- updated for AG Ui -----------------










# # server.py
# import os
# import logging
# import json
# from typing import Optional, Any, Dict
# from datetime import datetime
# from motor.motor_asyncio import AsyncIOMotorClient
# from dotenv import load_dotenv
# load_dotenv() 

# from mcp.server.fastmcp import FastMCP

# HOST = os.getenv("MCP_HOST", "127.0.0.1")
# PORT = int(os.getenv("MCP_PORT", "8000"))
# TRANSPORT = os.getenv("MCP_TRANSPORT", "streamable-http")

# MONGODB_URL = os.getenv("MONGO_URI")
# DATABASE_NAME = os.getenv("MONGO_DB")
# COLLECTION_NAME = os.getenv("MONGO_COLLECTION")

# logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
# logger = logging.getLogger("flightops.mcp.server")

# mcp = FastMCP("FlightOps MCP Server")

# _mongo_client: Optional[AsyncIOMotorClient] = None
# _db = None
# _col = None

# async def get_mongodb_client():
#     """Initialize and return the global Motor client, DB and collection."""
#     global _mongo_client, _db, _col
#     if _mongo_client is None:
#         logger.info("Connecting to MongoDB: %s", MONGODB_URL)
#         _mongo_client = AsyncIOMotorClient(MONGODB_URL)
#         _db = _mongo_client[DATABASE_NAME]
#         _col = _db[COLLECTION_NAME]
#     return _mongo_client, _db, _col

# def normalize_flight_number(flight_number: Any) -> Optional[int]:
#     """Convert flight_number to int. MongoDB stores it as int."""
#     if flight_number is None or flight_number == "":
#         return None
#     if isinstance(flight_number, int):
#         return flight_number
#     try:
#         return int(str(flight_number).strip())
#     except (ValueError, TypeError):
#         logger.warning(f"Could not normalize flight_number: {flight_number}")
#         return None

# def validate_date(date_str: str) -> Optional[str]:
#     """
#     Validate date_of_origin string. Accepts common formats.
#     Returns normalized ISO date string YYYY-MM-DD if valid, else None.
#     """
#     if not date_str or date_str == "":
#         return None
    
#     # Handle common date formats
#     formats = [
#         "%Y-%m-%d",      # 2024-06-23
#         "%d-%m-%Y",      # 23-06-2024
#         "%Y/%m/%d",      # 2024/06/23
#         "%d/%m/%Y",      # 23/06/2024
#         "%B %d, %Y",     # June 23, 2024
#         "%d %B %Y",      # 23 June 2024
#         "%b %d, %Y",     # Jun 23, 2024
#         "%d %b %Y"       # 23 Jun 2024
#     ]
    
#     for fmt in formats:
#         try:
#             dt = datetime.strptime(date_str, fmt)
#             return dt.strftime("%Y-%m-%d")
#         except ValueError:
#             continue
    
#     logger.warning(f"Could not parse date: {date_str}")
#     return None

# def make_query(carrier: str, flight_number: Optional[int], date_of_origin: str) -> Dict:
#     """
#     Build MongoDB query matching the actual database schema.
#     """
#     query = {}
    
#     # Add carrier if provided
#     if carrier:
#         query["flightLegState.carrier"] = carrier
    
#     # Add flight number as integer (as stored in DB)
#     if flight_number is not None:
#         query["flightLegState.flightNumber"] = flight_number
    
#     # Add date if provided
#     if date_of_origin:
#         query["flightLegState.dateOfOrigin"] = date_of_origin
    
#     logger.info(f"Built query: {json.dumps(query)}")
#     return query

# def response_ok(data: Any) -> str:
#     """Return JSON string for successful response."""
#     return json.dumps({"ok": True, "data": data}, indent=2, default=str)

# def response_error(msg: str, code: int = 400) -> str:
#     """Return JSON string for error response."""
#     return json.dumps({"ok": False, "error": {"message": msg, "code": code}}, indent=2)

# async def _fetch_one_async(query: dict, projection: dict) -> str:
#     """
#     Consistent async DB fetch and error handling.
#     Returns JSON string response.
#     """
#     try:
#         _, _, col = await get_mongodb_client()
#         logger.info(f"Executing query: {json.dumps(query)}")
        
#         result = await col.find_one(query, projection)
        
#         if not result:
#             logger.warning(f"No document found for query: {json.dumps(query)}")
#             return response_error("No matching document found.", code=404)
        
#         # Remove _id and _class to keep output clean
#         if "_id" in result:
#             result.pop("_id")
#         if "_class" in result:
#             result.pop("_class")
        
#         logger.info(f"Query successful")
#         return response_ok(result)
#     except Exception as exc:
#         logger.exception("DB query failed")
#         return response_error(f"DB query failed: {str(exc)}", code=500)

# # --- MCP Tools ---

# @mcp.tool()
# async def health_check() -> str:
#     """
#     Simple health check for orchestrators and clients.
#     Attempts a cheap DB ping.
#     """
#     try:
#         _, _, col = await get_mongodb_client()
#         doc = await col.find_one({}, {"_id": 1})
#         return response_ok({"status": "ok", "db_connected": doc is not None})
#     except Exception as e:
#         logger.exception("Health check DB ping failed")
#         return response_error("DB unreachable", code=503)

# @mcp.tool()
# async def get_flight_basic_info(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
#     """
#     Fetch basic flight information including carrier, flight number, date, stations, times, and status.
#     """
#     logger.info(f"get_flight_basic_info: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
#     # Normalize inputs
#     fn = normalize_flight_number(flight_number) if flight_number else None
#     dob = validate_date(date_of_origin) if date_of_origin else None
    
#     if date_of_origin and not dob:
#         return response_error("Invalid date_of_origin format. Expected YYYY-MM-DD or common date formats", 400)
    
#     query = make_query(carrier, fn, dob)
    
#     # Project basic flight information
#     projection = {
#         "flightLegState.carrier": 1,
#         "flightLegState.flightNumber": 1,
#         "flightLegState.suffix": 1,
#         "flightLegState.dateOfOrigin": 1,
#         "flightLegState.seqNumber": 1,
#         "flightLegState.startStation": 1,
#         "flightLegState.endStation": 1,
#         "flightLegState.startStationICAO": 1,
#         "flightLegState.endStationICAO": 1,
#         "flightLegState.scheduledStartTime": 1,
#         "flightLegState.scheduledEndTime": 1,
#         "flightLegState.flightStatus": 1,
#         "flightLegState.operationalStatus": 1,
#         "flightLegState.flightType": 1,
#         "flightLegState.blockTimeSch": 1,
#         "flightLegState.blockTimeActual": 1,
#         "flightLegState.flightHoursActual": 1
#     }
    
#     return await _fetch_one_async(query, projection)

# @mcp.tool()
# async def get_operation_times(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
#     """
#     Return estimated and actual operation times for a flight including takeoff, landing, block times.
#     """
#     logger.info(f"get_operation_times: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
#     fn = normalize_flight_number(flight_number) if flight_number else None
#     dob = validate_date(date_of_origin) if date_of_origin else None
    
#     if date_of_origin and not dob:
#         return response_error("Invalid date format.", 400)
    
#     query = make_query(carrier, fn, dob)
    
#     projection = {
#         "flightLegState.carrier": 1,
#         "flightLegState.flightNumber": 1,
#         "flightLegState.dateOfOrigin": 1,
#         "flightLegState.startStation": 1,
#         "flightLegState.endStation": 1,
#         "flightLegState.scheduledStartTime": 1,
#         "flightLegState.scheduledEndTime": 1,
#         "flightLegState.operation.estimatedTimes": 1,
#         "flightLegState.operation.actualTimes": 1,
#         "flightLegState.taxiOutTime": 1,
#         "flightLegState.taxiInTime": 1,
#         "flightLegState.blockTimeSch": 1,
#         "flightLegState.blockTimeActual": 1,
#         "flightLegState.flightHoursActual": 1
#     }
    
#     return await _fetch_one_async(query, projection)

# @mcp.tool()
# async def get_equipment_info(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
#     """
#     Get aircraft equipment details including aircraft type, registration (tail number), and configuration.
#     """
#     logger.info(f"get_equipment_info: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
#     fn = normalize_flight_number(flight_number) if flight_number else None
#     dob = validate_date(date_of_origin) if date_of_origin else None
    
#     query = make_query(carrier, fn, dob)
    
#     projection = {
#         "flightLegState.carrier": 1,
#         "flightLegState.flightNumber": 1,
#         "flightLegState.dateOfOrigin": 1,
#         "flightLegState.equipment.plannedAircraftType": 1,
#         "flightLegState.equipment.aircraft": 1,
#         "flightLegState.equipment.aircraftConfiguration": 1,
#         "flightLegState.equipment.aircraftRegistration": 1,
#         "flightLegState.equipment.assignedAircraftTypeIATA": 1,
#         "flightLegState.equipment.assignedAircraftTypeICAO": 1,
#         "flightLegState.equipment.assignedAircraftTypeIndigo": 1,
#         "flightLegState.equipment.assignedAircraftConfiguration": 1,
#         "flightLegState.equipment.tailLock": 1,
#         "flightLegState.equipment.onwardFlight": 1,
#         "flightLegState.equipment.actualOnwardFlight": 1
#     }
    
#     return await _fetch_one_async(query, projection)

# @mcp.tool()
# async def get_delay_summary(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
#     """
#     Summarize delay reasons, durations, and total delay time for a specific flight.
#     """
#     logger.info(f"get_delay_summary: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
#     fn = normalize_flight_number(flight_number) if flight_number else None
#     dob = validate_date(date_of_origin) if date_of_origin else None
    
#     query = make_query(carrier, fn, dob)
    
#     projection = {
#         "flightLegState.carrier": 1,
#         "flightLegState.flightNumber": 1,
#         "flightLegState.dateOfOrigin": 1,
#         "flightLegState.startStation": 1,
#         "flightLegState.endStation": 1,
#         "flightLegState.scheduledStartTime": 1,
#         "flightLegState.operation.actualTimes.offBlock": 1,
#         "flightLegState.delays": 1
#     }
    
#     return await _fetch_one_async(query, projection)

# @mcp.tool()
# async def get_fuel_summary(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
#     """
#     Retrieve fuel summary including planned vs actual fuel for takeoff, landing, and total consumption.
#     """
#     logger.info(f"get_fuel_summary: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
#     fn = normalize_flight_number(flight_number) if flight_number else None
#     dob = validate_date(date_of_origin) if date_of_origin else None
    
#     query = make_query(carrier, fn, dob)
    
#     projection = {
#         "flightLegState.carrier": 1,
#         "flightLegState.flightNumber": 1,
#         "flightLegState.dateOfOrigin": 1,
#         "flightLegState.startStation": 1,
#         "flightLegState.endStation": 1,
#         "flightLegState.operation.fuel": 1,
#         "flightLegState.operation.flightPlan.offBlockFuel": 1,
#         "flightLegState.operation.flightPlan.takeoffFuel": 1,
#         "flightLegState.operation.flightPlan.landingFuel": 1,
#         "flightLegState.operation.flightPlan.holdFuel": 1
#     }
    
#     return await _fetch_one_async(query, projection)

# @mcp.tool()
# async def get_passenger_info(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
#     """
#     Get passenger count and connection information for the flight.
#     """
#     logger.info(f"get_passenger_info: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
#     fn = normalize_flight_number(flight_number) if flight_number else None
#     dob = validate_date(date_of_origin) if date_of_origin else None
    
#     query = make_query(carrier, fn, dob)
    
#     projection = {
#         "flightLegState.carrier": 1,
#         "flightLegState.flightNumber": 1,
#         "flightLegState.dateOfOrigin": 1,
#         "flightLegState.pax": 1
#     }
    
#     return await _fetch_one_async(query, projection)

# @mcp.tool()
# async def get_crew_info(carrier: str = "", flight_number: str = "", date_of_origin: str = "") -> str:
#     """
#     Get crew connections and details for the flight.
#     """
#     logger.info(f"get_crew_info: carrier={carrier}, flight_number={flight_number}, date={date_of_origin}")
    
#     fn = normalize_flight_number(flight_number) if flight_number else None
#     dob = validate_date(date_of_origin) if date_of_origin else None
    
#     query = make_query(carrier, fn, dob)
    
#     projection = {
#         "flightLegState.carrier": 1,
#         "flightLegState.flightNumber": 1,
#         "flightLegState.dateOfOrigin": 1,
#         "flightLegState.crewConnections": 1
#     }
    
#     return await _fetch_one_async(query, projection)

# # ADD THE MISSING TIME CONVERSION TOOL
# @mcp.tool()
# async def convert_utc_to_local_time(utc_time_str: str, timezone_str: str) -> str:
#     """
#     Convert UTC time to local timezone.
    
#     Args:
#         utc_time_str: UTC datetime string (e.g., "2024-06-23 13:25")
#         timezone_str: Target timezone (e.g., "Asia/Kolkata", "America/New_York")
#     """
#     try:
#         from datetime import datetime
#         import pytz
        
#         # Parse UTC time
#         utc_time = datetime.strptime(utc_time_str, "%Y-%m-%d %H:%M")
#         utc_time = pytz.UTC.localize(utc_time)
        
#         # Convert to target timezone
#         target_tz = pytz.timezone(timezone_str)
#         local_time = utc_time.astimezone(target_tz)
        
#         result = {
#             "utc_time": utc_time.strftime("%Y-%m-%d %H:%M UTC"),
#             "local_time": local_time.strftime("%Y-%m-%d %H:%M %Z"),
#             "timezone": timezone_str
#         }
        
#         return response_ok(result)
        
#     except Exception as e:
#         logger.error(f"Time conversion error: {e}")
#         return response_error(f"Time conversion failed: {str(e)}", 400)

# @mcp.tool()
# async def raw_mongodb_query(query_json: str, limit: int = 10) -> str:
#     """
#     Execute a raw MongoDB query (stringified JSON) generated by the LLM or user.
#     """
#     def _safe_json_loads(text: str) -> dict:
#         """Convert query string to JSON safely."""
#         try:
#             return json.loads(text)
#         except json.JSONDecodeError:
#             try:
#                 fixed = text.replace("'", '"')
#                 return json.loads(fixed)
#             except Exception as e:
#                 raise ValueError(f"Invalid JSON query: {e}")

#     try:
#         _, _, col = await get_mongodb_client()

#         try:
#             query = _safe_json_loads(query_json)
#         except ValueError as e:
#             return response_error(f"Invalid JSON query: {str(e)}", 400)

#         if not isinstance(query, dict):
#             return response_error("Query must be a JSON object.", 400)

#         # Safety checks
#         forbidden_ops = ["$where", "$out", "$merge", "$accumulator", "$function"]
#         for key in query.keys():
#             if key in forbidden_ops or key.startswith("$"):
#                 return response_error(f"Operator '{key}' is not allowed.", 400)

#         limit = min(max(1, int(limit)), 50)

#         logger.info(f"Executing safe MongoDB query: {query} | limit={limit}")

#         cursor = col.find(query).sort("flightLegState.dateOfOrigin", -1).limit(limit)
#         docs = []
#         async for doc in cursor:
#             doc.pop("_id", None)
#             doc.pop("_class", None)
#             docs.append(doc)

#         if not docs:
#             return response_error("No documents found for the given query.", 404)

#         return response_ok({"count": len(docs), "documents": docs})

#     except Exception as exc:
#         logger.exception("raw_mongodb_query failed")
#         return response_error(f"Raw MongoDB query failed: {str(exc)}", 500)

# # --- Run MCP Server ---
# if __name__ == "__main__":
#     logger.info("Starting FlightOps MCP Server on %s:%s (transport=%s)", HOST, PORT, TRANSPORT)
#     logger.info("MongoDB URL: %s, Database: %s, Collection: %s", MONGODB_URL, DATABASE_NAME, COLLECTION_NAME)
#     mcp.run(transport="streamable-http")
























