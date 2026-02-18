CC = g++
CFLAGS = -Wall -O2
LIBS = -lusb-1.0

TARGET = viper_test
SOURCES = main.cpp viper_usb.cpp viper_ui.cpp viper_queue.cpp
OBJECTS = $(SOURCES:.cpp=.o)

all: $(TARGET)

$(TARGET): $(OBJECTS)
	$(CC) $(CFLAGS) -o $(TARGET) $(OBJECTS) $(LIBS)

%.o: %.cpp
	$(CC) $(CFLAGS) -c $< -o $@

clean:
	rm -f $(OBJECTS) $(TARGET)

.PHONY: all clean
