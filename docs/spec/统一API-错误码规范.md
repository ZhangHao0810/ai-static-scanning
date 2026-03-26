# 缁熶竴闈欐€佹壂鎻?API 閿欒鐮佽鑼?
## 1. 鏂囨。鐩殑

鏈枃妗ｇ敤浜庝负缁熶竴闈欐€佹壂鎻?API 鏈嶅姟瀹氫箟涓€濂楃ǔ瀹氥€佸彲璇汇€佸彲鎵╁睍鐨勯敊璇爜瑙勮寖銆?
鐩爣鏄繚璇侊細

- 绗笁鏂硅皟鐢ㄦ柟鍙互绋冲畾璇嗗埆閿欒绫诲瀷
- 寮€鍙戜唬鐞嗗彲浠ュ洿缁曢敊璇爜瀹炵幇缁熶竴寮傚父澶勭悊
- 娴嬭瘯鍙互鍩轰簬閿欒鐮佽璁＄ǔ瀹氭柇瑷€
- 鍚庣画鏂板鑳藉姏鏃朵粛鑳芥部鐢ㄥ悓涓€濂楄涔変綋绯?
## 2. 璁捐鍘熷垯

- 閿欒鐮佺ǔ瀹氾紝閬垮厤棰戠箒鍙樺姩
- 閿欒鐮佽〃杈锯€滈敊璇被鍒€濓紝鑰屼笉鏄繃搴︾粦瀹氭煇涓叿浣撳疄鐜扮粏鑺?- HTTP 鐘舵€佺爜璐熻矗绮楃矑搴﹀垎绫?- 涓氬姟閿欒鐮佽礋璐ｇ粏绮掑害璇箟
- 閿欒鍝嶅簲缁撴瀯缁熶竴

## 3. 缁熶竴閿欒鍝嶅簲缁撴瀯

寤鸿鎵€鏈夐敊璇兘杩斿洖濡備笅缁撴瀯锛?
```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "The request payload is invalid.",
    "details": {
      "field": "text"
    },
    "request_id": "req_123",
    "scan_id": null
  }
}
```

瀛楁寤鸿璇存槑锛?
- `code`
  - 绋冲畾涓氬姟閿欒鐮?- `message`
  - 闈㈠悜璋冪敤鏂圭殑浜虹被鍙娑堟伅
- `details`
  - 鍙€夛紝鐢ㄤ簬闄勫甫瀛楁銆佸紩鎿庛€侀檺鍒堕」绛変俊鎭?- `request_id`
  - 姣忔璇锋眰鍞竴鏍囪瘑锛屼究浜庢帓闅?- `scan_id`
  - 濡傛灉閿欒鍙戠敓鍦ㄦ壂鎻忎换鍔″垱寤哄悗锛屽彲鎼哄甫

## 4. HTTP 鐘舵€佺爜鏄犲皠寤鸿

| HTTP 鐘舵€佺爜 | 鐢ㄩ€?|
|-------------|------|
| `400` | 璇锋眰鏍煎紡姝ｇ‘浣嗕笟鍔″弬鏁伴潪娉?|
| `401` | 鏈璇佹垨 API Key 缂哄け |
| `403` | 宸茶璇佷絾鏃犳潈闄愯闂?|
| `404` | 璧勬簮涓嶅瓨鍦紝濡?scan_id 涓嶅瓨鍦?|
| `409` | 璧勬簮鐘舵€佸啿绐侊紝濡傞噸澶嶆彁浜ゃ€佷笉鍙彇娑?|
| `413` | 涓婁紶鍐呭杩囧ぇ |
| `415` | 鏂囦欢绫诲瀷涓嶆敮鎸?|
| `422` | 璇锋眰浣撶粨鏋勫悎娉曚絾瀛楁鏍￠獙澶辫触 |
| `429` | 瓒呭嚭闄愭祦鎴栭厤棰?|
| `500` | 鏈嶅姟鍐呴儴閿欒 |
| `502` | 涓婃父寮曟搸寮傚父鎴栦笉鍙敤 |
| `503` | 鏈嶅姟鏆傛椂涓嶅彲鐢ㄦ垨寮曟搸鏈氨缁?|
| `504` | 鎵弿鎵ц瓒呮椂 |

## 5. 閿欒鐮佸垎灞?
寤鸿鎸変互涓嬪嚑绫荤鐞嗭細

- 璁よ瘉涓庢巿鏉冪被
- 璇锋眰鏍￠獙绫?- 涓婁紶涓庤緭鍏ュ畨鍏ㄧ被
- 鎵弿鐩爣瀹夊叏绫?- 寮曟搸涓庢墽琛岀被
- 浠诲姟涓庤祫婧愮姸鎬佺被
- 闄愭祦涓庨厤棰濈被
- 绯荤粺鍐呴儴绫?
## 6. 閿欒鐮佹竻鍗?
### 6.1 璁よ瘉涓庢巿鏉冪被

| 閿欒鐮?| HTTP | 鍚箟 |
|--------|------|------|
| `UNAUTHORIZED` | 401 | 鏈彁渚涜璇佷俊鎭?|
| `INVALID_API_KEY` | 401 | API Key 鏃犳晥 |
| `API_KEY_DISABLED` | 403 | API Key 琚鐢?|
| `FORBIDDEN` | 403 | 鏃犳潈闄愯闂璧勬簮 |

### 6.2 璇锋眰鏍￠獙绫?
| 閿欒鐮?| HTTP | 鍚箟 |
|--------|------|------|
| `VALIDATION_ERROR` | 422 | 璇锋眰瀛楁鏍￠獙澶辫触 |
| `MISSING_REQUIRED_FIELD` | 422 | 缂哄皯蹇呭～瀛楁 |
| `INVALID_FIELD_VALUE` | 422 | 瀛楁鍊间笉鍚堟硶 |
| `UNSUPPORTED_SCAN_TYPE` | 400 | 涓嶆敮鎸佺殑鎵弿绫诲瀷 |
| `UNSUPPORTED_TARGET_MODE` | 400 | 涓嶆敮鎸佺殑鐩爣妯″紡 |
| `UNSUPPORTED_ENGINE` | 400 | 璇锋眰浜嗕笉鏀寔鐨勫紩鎿?|

### 6.3 涓婁紶涓庤緭鍏ュ畨鍏ㄧ被

| 閿欒鐮?| HTTP | 鍚箟 |
|--------|------|------|
| `UPLOAD_TOO_LARGE` | 413 | 涓婁紶鏂囦欢瓒呰繃闄愬埗 |
| `UNSUPPORTED_FILE_TYPE` | 415 | 鏂囦欢绫诲瀷涓嶆敮鎸?|
| `EMPTY_INPUT` | 400 | 杈撳叆涓虹┖ |
| `TEXT_TOO_LONG` | 413 | 鏂囨湰闀垮害瓒呴檺 |
| `ZIP_ENTRY_LIMIT_EXCEEDED` | 400 | ZIP 鏂囦欢鏉＄洰杩囧 |
| `ZIP_UNCOMPRESSED_SIZE_EXCEEDED` | 400 | ZIP 瑙ｅ帇鍚庢€讳綋绉秴闄?|
| `ZIP_PATH_TRAVERSAL_BLOCKED` | 400 | ZIP 涓寘鍚矾寰勭┛瓒婃潯鐩?|
| `INVALID_ARCHIVE` | 400 | 闈炴硶鍘嬬缉鍖呮垨鎹熷潖鏂囦欢 |

### 6.4 鎵弿鐩爣瀹夊叏绫?
| 閿欒鐮?| HTTP | 鍚箟 |
|--------|------|------|
| `INVALID_URL` | 400 | URL 鏍煎紡涓嶅悎娉?|
| `UNSUPPORTED_URL_SCHEME` | 400 | URL scheme 涓嶅厑璁?|
| `SSRF_BLOCKED` | 403 | 鐩爣鍛戒腑 SSRF 闃叉姢绛栫暐 |
| `PRIVATE_NETWORK_BLOCKED` | 403 | 鐩爣涓哄唴缃戞垨淇濈暀鍦板潃 |
| `LOCAL_PATH_DISABLED` | 403 | 褰撳墠閮ㄧ讲妯″紡涓嶅厑璁告湰鍦拌矾寰勬壂鎻?|
| `TARGET_DISCOVERY_FAILED` | 400 | 鏃犳硶璇嗗埆鎵弿鐩爣 |

### 6.5 寮曟搸涓庢墽琛岀被

| 閿欒鐮?| HTTP | 鍚箟 |
|--------|------|------|
| `ENGINE_UNAVAILABLE` | 503 | 寮曟搸鏈畨瑁呫€佹湭鍔犺浇鎴栨湭灏辩华 |
| `ENGINE_DISABLED` | 503 | 寮曟搸鍦ㄥ綋鍓嶇幆澧冭绂佺敤 |
| `ENGINE_CONFIGURATION_ERROR` | 500 | 寮曟搸閰嶇疆缂哄け鎴栦笉鍚堟硶 |
| `ENGINE_EXECUTION_FAILED` | 502 | 寮曟搸鎵ц澶辫触 |
| `ENGINE_TIMEOUT` | 504 | 寮曟搸鎵ц瓒呮椂 |
| `UPSTREAM_SERVICE_ERROR` | 502 | 涓婃父澶栭儴鏈嶅姟寮傚父 |
| `PARTIAL_ENGINE_FAILURE` | 200/207/500 | 澶氬紩鎿庢壂鎻忎腑閮ㄥ垎澶辫触 |

娉細

- `PARTIAL_ENGINE_FAILURE` 鏇撮€傚悎浣滀负缁撴灉璇箟鎴栫姸鎬佸瓧娈碉紝涓嶄竴瀹氬崟鐙綔涓洪《灞傞敊璇繑鍥?
### 6.6 浠诲姟涓庤祫婧愮姸鎬佺被

| 閿欒鐮?| HTTP | 鍚箟 |
|--------|------|------|
| `SCAN_NOT_FOUND` | 404 | scan_id 涓嶅瓨鍦?|
| `SCAN_ALREADY_FINISHED` | 409 | 浠诲姟宸茬粨鏉燂紝褰撳墠鎿嶄綔鍐茬獊 |
| `SCAN_NOT_READY` | 409 | 缁撴灉灏氭湭鍙敤 |
| `SCAN_CANCEL_NOT_ALLOWED` | 409 | 褰撳墠浠诲姟涓嶅彲鍙栨秷 |
| `IDEMPOTENCY_CONFLICT` | 409 | 骞傜瓑閿啿绐?|

### 6.7 闄愭祦涓庨厤棰濈被

| 閿欒鐮?| HTTP | 鍚箟 |
|--------|------|------|
| `RATE_LIMITED` | 429 | 璇锋眰閫熺巼瓒呴檺 |
| `CONCURRENCY_LIMIT_EXCEEDED` | 429 | 骞跺彂浠诲姟鏁拌秴闄?|
| `QUOTA_EXCEEDED` | 429 | 閰嶉鑰楀敖 |
| `ENGINE_USAGE_LIMIT_EXCEEDED` | 429 | 鏌愮被楂樻垚鏈紩鎿庝娇鐢ㄨ秴闄?|

### 6.8 绯荤粺鍐呴儴绫?
| 閿欒鐮?| HTTP | 鍚箟 |
|--------|------|------|
| `INTERNAL_ERROR` | 500 | 閫氱敤鍐呴儴閿欒 |
| `SERVICE_UNAVAILABLE` | 503 | 鏈嶅姟鏈氨缁垨缁存姢涓?|
| `DEPENDENCY_NOT_READY` | 503 | 渚濊禆璧勬簮鏈氨缁?|
| `PERSISTENCE_ERROR` | 500 | 鏁版嵁鎸佷箙鍖栧け璐?|
| `SERIALIZATION_ERROR` | 500 | 缁撴灉搴忓垪鍖栧け璐?|
| `RESULT_DATA_MISSING` | 500 | 任务状态已完成但结果数据缺失，可能存在数据损坏或写入不完整 |

## 7. 閿欒鐮佷娇鐢ㄥ缓璁?
### 7.1 浼樺厛杩斿洖绋冲畾閿欒鐮?
涓嶈鐩存帴鎶?Python 寮傚父鍚嶃€佷笂娓稿簱寮傚父鍚嶆毚闇蹭负姝ｅ紡閿欒鐮併€?
閿欒鐮佸簲璇ヤ繚鎸佺ǔ瀹氾紝渚嬪锛?
- 鐢?`ENGINE_EXECUTION_FAILED`
- 涓嶇敤 `ValueError`
- 涓嶇敤 `BadZipFile`
- 涓嶇敤 `litellm.BadRequestError`

搴曞眰寮傚父淇℃伅鍙斁鍏ワ細

- `details`
- 鏃ュ織
- debug 妯″紡杈撳嚭

### 7.2 寮曟搸閿欒涓嶈浼鎴愬畨鍏ㄧ粨鏋?
濡傛灉寮曟搸鎵ц澶辫触锛?
- 涓嶅簲鑷姩鎶婄粨鏋滄爣璁颁负 `safe`
- 搴旀槑纭繘鍏ワ細
  - 椤跺眰閿欒杩斿洖
  - 鎴栦换鍔＄粨鏋滀腑鐨?`partial_success` / `scan_failed`

### 7.3 澶氬紩鎿庡満鏅殑寤鸿琛ㄨ揪

瀵逛簬澶氬紩鎿庢壂鎻忥細

- 鍗曚釜寮曟搸澶辫触浣嗘暣浣撲换鍔′粛鍙畬鎴愭椂
  - 浠诲姟鐘舵€佸缓璁负 `partial_success`
  - 寮曟搸绾х粨鏋滃簲淇濈暀澶辫触淇℃伅
- 鎵€鏈夊紩鎿庨兘澶辫触鏃?  - 浠诲姟鐘舵€佸缓璁负 `failed`

## 8. 瀵规祴璇曠殑寤鸿

娴嬭瘯搴旇嚦灏戣鐩栦互涓嬮敊璇爜锛?
- `UNAUTHORIZED`
- `VALIDATION_ERROR`
- `UPLOAD_TOO_LARGE`
- `UNSUPPORTED_FILE_TYPE`
- `ZIP_PATH_TRAVERSAL_BLOCKED`
- `INVALID_URL`
- `SSRF_BLOCKED`
- `ENGINE_UNAVAILABLE`
- `ENGINE_EXECUTION_FAILED`
- `SCAN_NOT_FOUND`
- `RATE_LIMITED`
- `RESULT_DATA_MISSING`
- `INTERNAL_ERROR`

## 9. 瀵?OpenAPI 鐨勫缓璁?
鍦ㄦ寮?OpenAPI 鏂囨。涓紝寤鸿锛?
- 涓烘瘡涓牳蹇冩帴鍙ｈ嚦灏戝垪鍑?3-5 涓吀鍨嬮敊璇搷搴?- 涓洪€氱敤閿欒缁撴瀯寤虹珛缁熶竴 schema
- 璁?`code` 鎴愪负绋冲畾鏋氫妇

## 10. 鏈€缁堢粨璁?
缁熶竴 API 鐪熸闇€瑕佺ǔ瀹氱殑锛屼笉鍙槸鎴愬姛鍝嶅簲锛屼篃鍖呮嫭澶辫触鍝嶅簲銆?
涓€鍙ヨ瘽姒傛嫭锛?
`閿欒鐮佹槸绗笁鏂规帴鍏ヤ綋楠岀殑涓€閮ㄥ垎锛屼笉鏄唴閮ㄥ疄鐜扮粏鑺傘€俙