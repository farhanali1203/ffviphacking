from flask import Flask, request, jsonify
import asyncio
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
import binascii
import aiohttp
import requests
import json
import like_pb2
import uid_generator_pb2
import visit_count_pb2
from google.protobuf.message import DecodeError
from collections import OrderedDict
import urllib3
import traceback
import os
from datetime import datetime

# Disable SSL warnings for requests
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)

# ✅ Valid API keys
VALID_API_KEYS = {
    "PapajiFarhan"  # don't change warna api nhi chalega
}

# 🔢 Like limit tracking
daily_limit = 2000
used_count = 0


def load_tokens(region):
    try:
        filename = ""
        if region == "IND":
            filename = "token_ind.json"
        elif region in {"BR", "US", "SAC", "NA"}:
            filename = "token_br.json"
        else:
            filename = "token_bd.json"
        
        app.logger.info(f"Loading tokens from: {filename}")
        
        # Check if file exists
        if not os.path.exists(filename):
            app.logger.error(f"Token file not found: {filename}")
            # Create empty token file for testing
            with open(filename, "w") as f:
                json.dump([], f)
            return []
            
        with open(filename, "r") as f:
            tokens = json.load(f)
        
        app.logger.info(f"Loaded {len(tokens)} tokens for region {region}")
        return tokens
    except Exception as e:
        app.logger.error(f"Error loading tokens for region {region}: {e}")
        return []


def check_token_validity(token):
    """Check if token is valid (basic checks)"""
    if not token or len(token) < 50:
        return False, "Token too short or empty"
    
    # Basic JWT format check (should have 3 parts separated by dots)
    if token.count('.') != 2:
        return False, "Invalid JWT format"
    
    return True, "Token format looks valid"


def encrypt_message(plaintext):
    try:
        key = b'Yg&tc%DEuh6%Zc^8'
        iv = b'6oyZDr22E3ychjM%'
        cipher = AES.new(key, AES.MODE_CBC, iv)
        padded_message = pad(plaintext, AES.block_size)
        encrypted_message = cipher.encrypt(padded_message)
        return binascii.hexlify(encrypted_message).decode('utf-8')
    except Exception as e:
        app.logger.error(f"Error encrypting message: {e}")
        return None


def create_protobuf_message(user_id, region):
    try:
        message = like_pb2.like()
        message.uid = int(user_id)
        message.region = region
        return message.SerializeToString()
    except Exception as e:
        app.logger.error(f"Error creating protobuf message: {e}")
        return None


async def send_request(encrypted_uid, token, url):
    try:
        edata = bytes.fromhex(encrypted_uid)
        headers = {
            "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 9; ASUS_Z01QD Build/PI)",
            "Connection": "Keep-Alive",
            "Accept-Encoding": "gzip",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/x-www-form-urlencoded",
            "Expect": "100-continue",
            "X-Unity-Version": "2018.4.11f1",
            "X-GA": "v1 1",
            "ReleaseVersion": "OB51"
        }
        
        app.logger.info(f"Sending request to {url}")
        async with aiohttp.ClientSession() as session:
            async with session.post(url, data=edata, headers=headers, ssl=False, timeout=10) as response:
                response_text = await response.text()
                app.logger.info(f"Response status: {response.status}, length: {len(response_text)}")
                return response_text
    except Exception as e:
        app.logger.error(f"Exception in send_request: {e}")
        return None


async def send_multiple_requests(uid, region, url):
    try:
        protobuf_message = create_protobuf_message(uid, region)
        if protobuf_message is None:
            return None
        
        encrypted_uid = encrypt_message(protobuf_message)
        if encrypted_uid is None:
            return None
        
        tokens = load_tokens(region)
        if not tokens:
            app.logger.error(f"No tokens found for region {region}")
            return None
        
        # Filter valid tokens
        valid_tokens = []
        for token_data in tokens:
            token = token_data.get("token")
            is_valid, msg = check_token_validity(token)
            if is_valid:
                valid_tokens.append(token)
            else:
                app.logger.warning(f"Invalid token skipped: {msg}")
        
        if not valid_tokens:
            app.logger.error("No valid tokens available")
            return None
        
        app.logger.info(f"Using {len(valid_tokens)} valid tokens")
        
        tasks = []
        for i in range(min(5, len(valid_tokens))):  # Reduced to 5 for testing
            token = valid_tokens[i % len(valid_tokens)]
            tasks.append(send_request(encrypted_uid, token, url))
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return results
    except Exception as e:
        app.logger.error(f"Exception in send_multiple_requests: {e}")
        return None


def create_protobuf(uid):
    try:
        message = uid_generator_pb2.uid_generator()
        message.saturn_ = int(uid)
        message.garena = 1
        return message.SerializeToString()
    except ValueError as e:
        app.logger.error(f"Invalid UID format: {uid}. Error: {e}")
        raise ValueError(f"Invalid UID format: {uid}. Must be a numeric value.")
    except Exception as e:
        app.logger.error(f"Error creating uid protobuf: {e}")
        raise Exception(f"Failed to create protobuf for UID: {uid}")


def enc(uid):
    try:
        protobuf_data = create_protobuf(uid)
        if protobuf_data is None:
            return None
        encrypted = encrypt_message(protobuf_data)
        if encrypted is None:
            raise Exception("Encryption failed")
        return encrypted
    except Exception as e:
        app.logger.error(f"Error in enc function: {e}")
        return None


def get_region_url(region, endpoint="GetPlayerPersonalShow"):
    """Get the correct URL based on region and endpoint"""
    if endpoint == "GetPlayerPersonalShow":
        if region == "IND":
            return "https://client.ind.freefiremobile.com/GetPlayerPersonalShow"
        elif region in {"BR", "US", "SAC", "NA"}:
            return "https://client.us.freefiremobile.com/GetPlayerPersonalShow"
        else:
            return "https://clientbp.ggblueshark.com/GetPlayerPersonalShow"
    elif endpoint == "LikeProfile":
        if region == "IND":
            return "https://client.ind.freefiremobile.com/LikeProfile"
        elif region in {"BR", "US", "SAC", "NA"}:
            return "https://client.us.freefiremobile.com/LikeProfile"
        else:
            return "https://clientbp.ggblueshark.com/LikeProfile"


def make_request(encrypted_uid, region, token):
    try:
        url = get_region_url(region, "GetPlayerPersonalShow")
        
        if not encrypted_uid:
            app.logger.error("No encrypted UID provided")
            return None
        
        if not token:
            app.logger.error("No token provided")
            return None
        
        # Check token validity
        is_valid, msg = check_token_validity(token)
        if not is_valid:
            app.logger.error(f"Invalid token: {msg}")
            return None
        
        edata = bytes.fromhex(encrypted_uid)
        headers = {
            "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 9; ASUS_Z01QD Build/PI)",
            "Connection": "Keep-Alive",
            "Accept-Encoding": "gzip",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/x-www-form-urlencoded",
            "Expect": "100-continue",
            "X-Unity-Version": "2018.4.11f1",
            "X-GA": "v1 1",
            "ReleaseVersion": "OB51"
        }
        
        app.logger.info(f"Making request to: {url}")
        app.logger.info(f"Token (first 20 chars): {token[:20]}...")
        
        response = requests.post(url, data=edata, headers=headers, verify=False, timeout=10)
        
        app.logger.info(f"Response status: {response.status_code}")
        app.logger.info(f"Response content length: {len(response.content)}")
        
        if response.status_code != 200:
            app.logger.error(f"HTTP Error: {response.status_code}, Response: {response.text[:200]}")
            return None
        
        if not response.content:
            app.logger.error("Empty response received")
            return None
        
        # Try to parse the protobuf
        decoded = visit_count_pb2.Info()
        try:
            decoded.ParseFromString(response.content)
            app.logger.info("Successfully parsed protobuf response")
            return decoded
        except DecodeError as e:
            app.logger.error(f"Protobuf DecodeError: {e}")
            # Try to print raw response for debugging
            app.logger.error(f"Raw response (hex): {binascii.hexlify(response.content[:100])}")
            return None
        
    except requests.exceptions.Timeout:
        app.logger.error("Request timeout")
        return None
    except requests.exceptions.ConnectionError:
        app.logger.error("Connection error")
        return None
    except Exception as e:
        app.logger.error(f"Error in make_request: {e}")
        app.logger.error(traceback.format_exc())
        return None


@app.route('/like', methods=['GET'])
def handle_requests():
    global used_count

    # ✅ API key check
    api_key = request.args.get("key")
    if api_key not in VALID_API_KEYS:
        result = OrderedDict([
            ("error", "Invalid or missing API key"),
            ("status", 3)
        ])
        return app.response_class(
            response=json.dumps(result, separators=(',', ':')),
            status=401,
            mimetype='application/json'
        )

    uid = request.args.get("uid")
    region = request.args.get("region", "").upper()
    
    app.logger.info(f"Received request - UID: {uid}, Region: {region}")
    
    if not uid:
        return {"error": "UID is required"}, 400
    if not region:
        return {"error": "Region is required"}, 400
    
    # Validate UID is numeric
    try:
        uid_int = int(uid)
        if uid_int <= 0:
            return {"error": "UID must be a positive number"}, 400
    except ValueError:
        return {"error": "UID must be a numeric value"}, 400

    try:
        # Get tokens
        tokens = load_tokens(region)
        if not tokens:
            app.logger.error(f"No tokens loaded for region {region}")
            return {"error": f"No tokens available for region {region}. Please add tokens to token_{region.lower()}.json"}, 500
        
        app.logger.info(f"Found {len(tokens)} tokens")
        
        # Encrypt UID
        encrypted_uid = enc(uid)
        if encrypted_uid is None:
            app.logger.error("Failed to encrypt UID")
            return {"error": "Failed to encrypt UID. Please check UID format."}, 400
        
        app.logger.info(f"Encrypted UID generated")
        
        # Try each token until one works
        before = None
        working_token = None
        
        for token_data in tokens:
            token = token_data.get('token')
            if not token:
                continue
            
            is_valid, msg = check_token_validity(token)
            if not is_valid:
                app.logger.warning(f"Skipping invalid token: {msg}")
                continue
            
            app.logger.info(f"Testing token (first 20 chars): {token[:20]}...")
            before = make_request(encrypted_uid, region, token)
            
            if before is not None and hasattr(before, 'AccountInfo') and before.AccountInfo:
                working_token = token
                app.logger.info("Found working token!")
                break
        
        if before is None or not hasattr(before, 'AccountInfo') or not before.AccountInfo:
            app.logger.error("Failed to get player info with any token")
            return {"error": "Failed to get player info. Possible reasons: 1) UID doesn't exist, 2) All tokens are expired, 3) Server error"}, 500
        
        before_like = before.AccountInfo.Likes if hasattr(before.AccountInfo, 'Likes') else 0
        app.logger.info(f"Initial likes: {before_like}")
        
        # Get URL for liking
        url = get_region_url(region, "LikeProfile")
        app.logger.info(f"Like endpoint: {url}")
        
        # Send like requests
        results = asyncio.run(send_multiple_requests(uid, region, url))
        
        # Get final info using the same working token
        after = make_request(encrypted_uid, region, working_token)
        if after is None:
            app.logger.error("Failed to get final player info")
            return {"error": "Failed to get final info after liking"}, 500
        
        after_like = after.AccountInfo.Likes if hasattr(after.AccountInfo, 'Likes') else 0
        like_given = after_like - before_like
        
        app.logger.info(f"Final likes: {after_like}, Likes given: {like_given}")
        
        status = 1 if like_given > 0 else 2

        # ✅ Count only when successful (status == 1)
        if status == 1:
            used_count += 1

        remaining = max(daily_limit - used_count, 0)

        result = OrderedDict([
            ("LikesGivenByAPI", like_given),
            ("LikesafterCommand", after_like),
            ("LikesbeforeCommand", before_like),
            ("PlayerNickname", after.AccountInfo.PlayerNickname if hasattr(after.AccountInfo, 'PlayerNickname') else "Unknown"),
            ("Level", after.AccountInfo.Levels if hasattr(after.AccountInfo, 'Levels') else 0),
            ("Region", after.AccountInfo.PlayerRegion if hasattr(after.AccountInfo, 'PlayerRegion') else region),
            ("UID", after.AccountInfo.UID if hasattr(after.AccountInfo, 'UID') else uid),
            ("status", status),
            ("daily_limit", daily_limit),
            ("used", used_count),
            ("remaining", remaining)
        ])

        return app.response_class(
            response=json.dumps(result, separators=(',', ':')),
            status=200,
            mimetype='application/json'
        )

    except ValueError as e:
        app.logger.error(f"ValueError: {e}")
        return {"error": str(e)}, 400
    except Exception as e:
        app.logger.error(f"Error in /like endpoint: {e}")
        app.logger.error(traceback.format_exc())
        return {"error": f"Internal server error: {str(e)}"}, 500


# 🆕 Debug endpoint for tokens
@app.route('/debug/tokens', methods=['GET'])
def debug_tokens():
    region = request.args.get("region", "IND").upper()
    tokens = load_tokens(region)
    
    token_info = []
    for i, token_data in enumerate(tokens[:3]):  # Show first 3 tokens
        token = token_data.get('token', '')
        is_valid, msg = check_token_validity(token)
        token_info.append({
            "index": i,
            "valid": is_valid,
            "message": msg,
            "length": len(token),
            "prefix": token[:20] + "..." if len(token) > 20 else token
        })
    
    return {
        "region": region,
        "total_tokens": len(tokens),
        "token_files_exist": {
            "token_ind.json": os.path.exists("token_ind.json"),
            "token_br.json": os.path.exists("token_br.json"),
            "token_bd.json": os.path.exists("token_bd.json")
        },
        "tokens": token_info,
        "server_time": datetime.now().isoformat()
    }


# 🆕 /remain endpoint
@app.route('/remain', methods=['GET'])
def remain_info():
    global used_count

    remaining = max(daily_limit - used_count, 0)
    data = {
        "daily_limit": daily_limit,
        "remaining": remaining,
        "used": used_count,
        "reset_info": "4:00 AM IST",
        "server_time": datetime.now().isoformat()
    }
    return jsonify(data)


# 🆕 Health check endpoint
@app.route('/health', methods=['GET'])
def health_check():
    return {
        "status": "ok", 
        "message": "API is running",
        "version": "1.0",
        "server_time": datetime.now().isoformat()
    }, 200


# 🆕 Test endpoint (no API key required)
@app.route('/test', methods=['GET'])
def test_endpoint():
    return {
        "message": "API is working!",
        "endpoints": {
            "/like?key=YOUR_KEY&uid=PLAYER_UID&region=REGION": "Send likes",
            "/remain": "Check remaining likes",
            "/health": "Health check",
            "/debug/tokens?region=IND": "Debug tokens"
        },
        "example": "/like?key=PapajiFarhan&uid=123456789&region=IND"
    }


if __name__ == '__main__':
    app.run(debug=True, use_reloader=False, host='0.0.0.0', port=5000)