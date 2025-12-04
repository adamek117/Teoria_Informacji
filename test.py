import os
import time
from collections import defaultdict

MAX_BITS = 32
LOW_MASK = (1 << MAX_BITS) - 1
HALF = 1 << (MAX_BITS - 1)
QUARTER = 1 << (MAX_BITS - 2)


class AdaptiveModel:
    def __init__(self, symbol_count=65536, initial_counts=None):
        self.counts = defaultdict(int)
        self.cumulative = []
        self.symbol_count = symbol_count
        self.total = 0

        if initial_counts:
            for symbol, count in initial_counts.items():
                self.counts[symbol] = count
                self.total += count
            # Dostosuj symbol_count do maksymalnego symbolu
            max_symbol = max(initial_counts.keys()) if initial_counts else 0
            self.symbol_count = max(max_symbol + 1, symbol_count)
        else:
            for i in range(symbol_count):
                self.counts[i] = 1
            self.total = symbol_count

        self._update_cumulative()

    def _update_cumulative(self):
        self.cumulative = []
        total = 0
        for s in range(self.symbol_count):
            total += self.counts[s]
            self.cumulative.append(total)

    def update_model(self, symbol):
        self.counts[symbol] += 1
        self.total += 1
        self._update_cumulative()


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

    def encode(self, data, model):
        for char in data:
            symbol = ord(char)
            self._encode_symbol(symbol, model)
        self._finalize()
        return self._pack_bits()

    def _encode_symbol(self, symbol, model):
        range_size = self.high - self.low + 1
        cum_low = model.cumulative[symbol - 1] if symbol > 0 else 0
        cum_high = model.cumulative[symbol]

        self.high = self.low + (range_size * cum_high) // model.total - 1
        self.low = self.low + (range_size * cum_low) // model.total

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

            self.low <<= 1
            self.high = (self.high << 1) | 1

    def _finalize(self):
        self.pending_bits += 1
        if self.low < QUARTER:
            self._emit_bit(0)
        else:
            self._emit_bit(1)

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
        self.bit_io = BitIO(data)
        self.value = 0
        for _ in range(MAX_BITS):
            self.value = (self.value << 1) | self.bit_io.read_bit()
        self.low = 0
        self.high = LOW_MASK

    def decode(self, text_length, model):
        result = []
        for _ in range(text_length):
            symbol = self._decode_symbol(model)
            result.append(chr(symbol))
        return ''.join(result)

    def _decode_symbol(self, model):
        range_size = self.high - self.low + 1
        scaled_value = ((self.value - self.low) * model.total - 1) // range_size

        symbol = self._find_symbol(scaled_value, model)
        self._update_range(symbol, model)
        return symbol

    def _find_symbol(self, scaled_value, model):
        low, high = 0, model.symbol_count - 1
        while low <= high:
            mid = (low + high) // 2
            if model.cumulative[mid] <= scaled_value:
                symbol = mid
                low = mid + 1
            else:
                high = mid - 1
        return symbol

    def _update_range(self, symbol, model):
        range_size = self.high - self.low + 1
        cum_low = model.cumulative[symbol - 1] if symbol > 0 else 0
        cum_high = model.cumulative[symbol]

        self.high = self.low + (range_size * cum_high) // model.total - 1
        self.low = self.low + (range_size * cum_low) // model.total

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

            self.low <<= 1
            self.high = (self.high << 1) | 1
            self.value = (self.value << 1) | self.bit_io.read_bit()


class BitIO:
    def __init__(self, data):
        self.data = data
        self.byte_pos = 0
        self.bit_pos = 0

    def read_bit(self):
        if self.byte_pos >= len(self.data):
            return 0
        bit = (self.data[self.byte_pos] >> (7 - self.bit_pos)) & 1
        self.bit_pos += 1
        if self.bit_pos == 8:
            self.bit_pos = 0
            self.byte_pos += 1
        return bit


def main():
    # Ścieżki plików
    input_path = "data/full/MalyKsiaze-English.txt"
    encoded_path = "results/encoded.bin"
    decoded_path = "results/decoded.txt"

    # 1. Wczytaj tekst wejściowy
    try:
        with open(input_path, 'r', encoding='utf-8') as f:
            text = f.read()
        print(f"Wczytano tekst z {input_path} ({len(text)} znaków)")
    except FileNotFoundError:
        print(f"Plik {input_path} nie istnieje, używam tekstu przykładowego")
        text = "Ala ma kota, a kot ma Alę. ŁÓDŹ ŹREBĘ ŻYŁY ąęćźżńłó"

    # 2. Oblicz częstotliwości znaków
    frequencies = defaultdict(int)
    for char in text:
        frequencies[char] += 1

    # 3. Stwórz model adaptacyjny
    symbol_frequencies = {ord(char): count for char, count in frequencies.items()}
    model = AdaptiveModel(initial_counts=symbol_frequencies)

    # 4. Inicjalizacja kodera
    start_time = time.time()
    encoder = ArithmeticEncoder()

    # 5. Kodowanie
    encoded_data = encoder.encode(text, model)
    encode_time = time.time() - start_time

    # 6. Zapisz skompresowane dane
    with open(encoded_path, 'wb') as f:
        f.write(encoded_data)

    # 7. Wczytaj skompresowane dane
    with open(encoded_path, 'rb') as f:
        compressed_data = f.read()

    # 8. Inicjalizacja dekodera
    start_time = time.time()
    decoder = ArithmeticDecoder(compressed_data)

    # 9. Dekodowanie
    decoded_text = decoder.decode(len(text), model)
    decode_time = time.time() - start_time

    # 10. Zapisz i zweryfikuj
    with open(decoded_path, 'w', encoding='utf-8') as f:
        f.write(decoded_text)

    # 11. Statystyki
    original_size = len(text.encode('utf-8'))
    compressed_size = os.path.getsize(encoded_path)

    print("\nWyniki kompresji:")
    print(f"Rozmiar oryginalny: {original_size} bajtów")
    print(f"Rozmiar skompresowany: {compressed_size} bajtów")
    print(f"Współczynnik kompresji: {compressed_size / original_size:.2f}")
    print(f"Czas kodowania: {encode_time:.4f}s")
    print(f"Czas dekodowania: {decode_time:.4f}s")
    print(f"Poprawność dekodowania: {text == decoded_text}")


if __name__ == "__main__":
    main()
