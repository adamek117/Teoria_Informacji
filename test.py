import os
import time
from collections import defaultdict

MAX_BITS = 16  # Zmniejszona precyzja dla lepszej wydajności
LOW_MASK = (1 << MAX_BITS) - 1
HALF = 1 << (MAX_BITS - 1)
QUARTER = 1 << (MAX_BITS - 2)


class AdaptiveModel:
    def __init__(self):
        self.counts = defaultdict(lambda: 1)
        self.total = 256  # Początkowa suma dla 256 symboli

    def update(self, symbol):
        self.counts[symbol] += 1
        self.total += 1

    def get_range(self, symbol):
        cum = 0
        for i in range(symbol):
            cum += self.counts[i]
        return (cum, cum + self.counts[symbol])


class ArithmeticEncoder:
    def __init__(self):
        self.low = 0
        self.high = LOW_MASK
        self.pending_bits = 0
        self.buffer = []

    def _emit_bit(self, bit):
        self.buffer.append(bit)
        for _ in range(self.pending_bits):
            self.buffer.append(1 - bit)
        self.pending_bits = 0

    def encode(self, data):
        model = AdaptiveModel()
        for symbol in map(ord, data):
            low, high = model.get_range(symbol)
            range_size = self.high - self.low + 1

            # Update bounds
            self.high = self.low + (high * range_size) // model.total - 1
            self.low = self.low + (low * range_size) // model.total

            # Scaling operations
            while True:
                if self.high < HALF:
                    self._emit_bit(0)
                elif self.low >= HALF:
                    self._emit_bit(1)
                    self.low -= HALF
                    self.high -= HALF
                elif self.low >= QUARTER and self.high < 3 * QUARTER:
                    self.pending_bits += 1
                    self.low -= QUARTER
                    self.high -= QUARTER
                else:
                    break

                self.low = (self.low << 1) & LOW_MASK
                self.high = ((self.high << 1) | 1) & LOW_MASK

            model.update(symbol)

        # Finalization
        self.pending_bits += 1
        if self.low < QUARTER:
            self._emit_bit(0)
        else:
            self._emit_bit(1)

        return self._pack_bits()

    def _pack_bits(self):
        byte_array = bytearray()
        current_byte = 0
        bit_count = 0

        for bit in self.buffer:
            current_byte = (current_byte << 1) | bit
            bit_count += 1
            if bit_count == 8:
                byte_array.append(current_byte)
                current_byte = 0
                bit_count = 0

        if bit_count > 0:
            current_byte <<= (8 - bit_count)
            byte_array.append(current_byte)

        return bytes(byte_array)


class ArithmeticDecoder:
    def __init__(self, data):
        self.data = data
        self.value = 0
        self.bit_pos = 0
        self.byte_pos = 0

        # Load initial bits
        for _ in range(MAX_BITS):
            self.value = (self.value << 1) | self._read_bit()

    def _read_bit(self):
        if self.byte_pos >= len(self.data):
            return 0

        bit = (self.data[self.byte_pos] >> (7 - (self.bit_pos % 8))) & 1
        self.bit_pos += 1
        if self.bit_pos % 8 == 0:
            self.byte_pos += 1
        return bit

    def decode(self, length):
        model = AdaptiveModel()
        result = []
        self.low = 0
        self.high = LOW_MASK

        for _ in range(length):
            range_size = self.high - self.low + 1
            scaled_value = ((self.value - self.low) * model.total) // range_size

            # Find symbol
            symbol = 0
            cum = 0
            while symbol < 255 and cum + model.counts[symbol] <= scaled_value:
                cum += model.counts[symbol]
                symbol += 1

            # Update bounds
            low, high = model.get_range(symbol)
            self.high = self.low + (high * range_size) // model.total - 1
            self.low = self.low + (low * range_size) // model.total

            # Scaling operations
            while True:
                if self.high < HALF:
                    pass
                elif self.low >= HALF:
                    self.low -= HALF
                    self.high -= HALF
                    self.value -= HALF
                elif self.low >= QUARTER and self.high < 3 * QUARTER:
                    self.low -= QUARTER
                    self.high -= QUARTER
                    self.value -= QUARTER
                else:
                    break

                self.low = (self.low << 1) & LOW_MASK
                self.high = ((self.high << 1) | 1) & LOW_MASK
                self.value = (self.value << 1) | self._read_bit()

            model.update(symbol)
            result.append(chr(symbol))

        return ''.join(result)


def main():
    # Test with sample text
    try:
        with open("data/short/MalyKsiaz/English.txt", 'r', encoding='utf-8') as f:
            text = f.read()
        print(f"Wczytano plik o długości {len(text)} znaków")
    except FileNotFoundError:
        print("Plik nie istnieje, używam przykładowego tekstu")
        text = "Nadal działa poprawnie! ąęćźżńłóĘĄŚŁŻŹĆŃÓ"

    # Encoding
    encoder = ArithmeticEncoder()
    encoded = encoder.encode(text)

    # Decoding
    decoder = ArithmeticDecoder(encoded)
    decoded = decoder.decode(len(text))

    # Verification
    print("Original:", text)
    print("Decoded: ", decoded)
    print("Match:", decoded == text)

    # Compression stats
    original_size = len(text.encode('utf-8'))
    compressed_size = len(encoded)
    print(f"Compression ratio: {compressed_size / original_size:.2f}")


if __name__ == "__main__":
    main()
