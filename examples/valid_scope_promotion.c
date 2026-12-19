int count = 1;
float total = count + .5;
for (int i = 0; i < 2.5; i = i + 1) {
    float count = total;
    total = -(count + i);
}
count = count % 2;
