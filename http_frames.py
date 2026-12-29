from typing import TypedDict, Required, NotRequired
from dataclasses import dataclass
import warnings

# hoping to write hpack myself, this is just temporary
# might stay temporary for a bit lol
# Decoder imported for validation reasons mostly
from hpack import Encoder, Decoder

class EmptySettings(Warning): ...
class InvalidSettingName(Exception): ...
class InvalidFrameData(Exception): ...
class InvalidFrameHeaderLength(Exception): ...
class TooManyHeaders(Exception): ... # maybe wont need

class FrameDict(TypedDict):
    FRAME_TYPE: Required[str]
    FRAME_FLAGS: NotRequired[bytes]
    STREAM_IDENTIFIER: NotRequired[bytes | int]
    DATA: NotRequired[bytes]

@dataclass
class FrameStruct:
    FRAME_DATA_LENGTH: bytes # 3
    FRAME_TYPE: bytes # 1

    FRAME_FLAGS: bytes # 1
    STREAM_IDENTIFIER: bytes | int # 3

    DATA: bytes = b''

    def __post_init__(self): 
        self._validate()

    def _validate(self):
        # type checking
        for name in ("FRAME_DATA_LENGTH", "FRAME_TYPE", "FRAME_FLAGS", "DATA"):
            attribute_value = getattr(self, name)
            if not isinstance(attribute_value, bytes):
                raise InvalidFrameData(f"{name} is not a valid data type. Should be passed as bytes.")

        # more type checking
        if not isinstance(self.STREAM_IDENTIFIER, (int, bytes)): 
            raise InvalidFrameData("STREAM_IDENTIFIER is not a valid data type. Should be passed as bytes or int.")

        # convert int input to bytes
        if isinstance(self.STREAM_IDENTIFIER, int):
            #validate that an int is larger than 0 and within 3 bytes.
            if self.STREAM_IDENTIFIER <= 0xFFFFFF and self.STREAM_IDENTIFIER >= 0: 
                self.STREAM_IDENTIFIER = int.to_bytes(self.STREAM_IDENTIFIER, length=3, byteorder="big")
            else:
                raise InvalidFrameHeaderLength("STREAM_IDENTIFIER header was passed as an invalid int")

        # length checking
        if not len(self.FRAME_DATA_LENGTH) == 3 or not len(self.STREAM_IDENTIFIER) == 3:
            raise InvalidFrameHeaderLength("Frame headers FRAME_DATA_LENGTH or STREAM_IDENTIFIER are an incorrect amount of bytes (should be 3 bytes)")
        if not len(self.FRAME_TYPE) == 1 or not len(self.FRAME_FLAGS) == 1:
            raise InvalidFrameHeaderLength("Frame headers FRAME_TYPE or FRAME_FLAGS are an incorrect amount of bytes (should be 1 byte)")

        # verify frame data value
        if not int.from_bytes(self.FRAME_DATA_LENGTH, byteorder="big") == len(self.DATA):
            raise InvalidFrameData("Provided DATA header is not the same length as stated in FRAME_DATA_LENGTH header.")

    def to_bytes(self):
        RESERVED_BYTE = bytes(1) #using a byte instead of designated bit, mostly for simplicity at the moment
        # using reserved byte instead of reserved bit (as in spec) cuts stream identifier down 7 bits, making it 3 bytes.

        return self.FRAME_DATA_LENGTH + self.FRAME_TYPE + self.FRAME_FLAGS + RESERVED_BYTE + self.STREAM_IDENTIFIER + self.DATA
    
class Frame:
    '''
    Super class for HTTP/2 frames
    '''

    # not all frame types are going to be used by the client, just have them here incase
    FRAME_TYPES = {
        "DATA": 0x00,
        "HEADERS": 0x01,
        "PRIORITY": 0x02,
        "RST_STREAM": 0x03,
        "SETTINGS": 0x04,
        "PUSH_PROMISE": 0x05,
        "PING": 0x06,
        "GOAWAY": 0x07,
        "WINDOW_UPDATE": 0x08,
        "CONTINUATION": 0x09
    }

    def __init__(self, frameData: FrameDict):
        flags = frameData.get("FRAME_FLAGS")
        sid = frameData.get("STREAM_IDENTIFIER")
        dat = frameData.get("DATA")

        # allow for none type using the FrameDict, generate empty values.
        accepted_nonetypes = ("FRAME_FLAGS","STREAM_IDENTIFIER","DATA")

        for accepted_nonetype in accepted_nonetypes:
            if frameData.get(accepted_nonetype) == None or frameData.get(accepted_nonetype) == b'':
                if accepted_nonetype == "STREAM_IDENTIFIER":
                    sid = bytes(3)
                if accepted_nonetype == "FRAME_FLAGS":
                    flags = bytes(1)
                if accepted_nonetype == "DATA":
                    dat = b''
                    
        self.frameStruct = FrameStruct(
            FRAME_DATA_LENGTH = self._calculate_frame_len(dat),
            FRAME_TYPE = self._frame_type_to_byte(frameData.get("FRAME_TYPE")),

            # will update these to be more user friendly when i use them
            FRAME_FLAGS = flags, 
            STREAM_IDENTIFIER = sid,

            DATA = dat # data should be handled per child class, not on the super class
        )

    def _frame_type_to_byte(self, frameType: str) -> bytes:
        lookup = self.FRAME_TYPES.get(frameType)
        if not lookup == None: 
            return int.to_bytes(lookup, length=1, byteorder="big")

    def _calculate_frame_len(self, data: bytes) -> bytes:
        frame_data_len = int.to_bytes(len(data) if data else 0, length=3, byteorder="big")

        return frame_data_len

    def to_bytes(self) -> bytes:
        return self.frameStruct.to_bytes()

class SettingsFrame(Frame):
    '''
    Class object for generating an HTTP/2 settings frame
    '''

    # need to support adding ACK flag but thats for later
    SETTING_INFO = {
        "SETTINGS_HEADER_TABLE_SIZE": 0x01,
        "SETTINGS_ENABLE_PUSH": 0x02,
        "SETTINGS_MAX_CONCURRENT_STREAMS": 0x03,
        "SETTINGS_INITIAL_WINDOW_SIZE": 0x04,
        "SETTINGS_MAX_FRAME_SIZE": 0x05,
        "SETTINGS_MAX_HEADER_LIST_SIZE": 0x06
    }

    def __init__(self, data: dict):
        if not data:
            warnings.warn("Invalid settings object, missing keys or values. Using basic setup.", EmptySettings)
            data = self._get_default()

        super().__init__({
            "FRAME_TYPE": "SETTINGS",
            "DATA": self._data_dict_to_bytes(data)
        })

    def _get_default(self) -> dict[str, bytes]:
        default_data = {
            "SETTINGS_MAX_CONCURRENT_STREAMS": bytes.fromhex("00000064"),
            "SETTINGS_INITIAL_WINDOW_SIZE": bytes.fromhex("0000ffff")
        }

        return default_data
    
    def _data_dict_to_bytes(self, data: dict) -> bytes:
        end = b''
        for key in data:
            end = end + self._decode_key_name(key) + data[key]

        return end
    
    def _decode_key_name(self, key: str) -> bytes:
        value = self.SETTING_INFO.get(key)

        if not value:
            raise InvalidSettingName("Invalid setting name has been provided. To see all valid setting names you can call `SettingsData.get_valid_names()`")

        return int.to_bytes(value, length = 2, byteorder="big")
    
    @classmethod
    def get_valid_names(self) -> list: return list(self.SETTING_INFO.keys())

# Headers frame is nowhere near finished, alot of this is tbd
class HeadersFrame(Frame): 
    '''
    Class object for generating an HTTP/2 headers frame
    '''
    def __init__(self, headers: dict):
        # segment has to be 255 bytes long

        hpack_encoder = Encoder()
        headers_list = self._headers_dict_to_tuple_cluster(headers)

        super().__init__({
            "FRAME_TYPE": "HEADERS",
            "DATA": hpack_encoder.encode(headers_list)
        })

    def _headers_dict_to_tuple_cluster(self, data: dict) -> list:
        end = []
        for key, value in enumerate(data): end.append((key, value))

        return end

    def _data_dict_to_bytes(self, data: dict) -> bytes:
        end = b''
        for key in data:
            end = end + self._decode_key_name(key) + data[key]

        return end
