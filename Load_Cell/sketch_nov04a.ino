
#include <HX711.h>

constexpr byte HX711_DOUT = 22;
constexpr byte HX711_SCK  = 24;
constexpr byte SAMPLES_PER_READING = 3;

HX711 scale;

void setup() {
  Serial.begin(115200);
  scale.begin(HX711_DOUT, HX711_SCK, 128); 
}

void loop() {
  if (!scale.wait_ready_timeout(1200)) {
    Serial.println("# ERROR: HX711 not ready; check wiring/power");
    delay(250);
    return;
  }

  long counts = scale.read_average(SAMPLES_PER_READING);
  Serial.print(millis());
  Serial.print(',');
  Serial.println(counts);

  delay(200); // roughly 2 readings/second for a typical 10 SPS HX711
}
