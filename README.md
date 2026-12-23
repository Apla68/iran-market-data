
name: Source Check

on:
  workflow_dispatch:
  push:
    branches:
      - main

jobs:
  source-check:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout
        uses: actions/checkout@v4

      - name: Check workflow
        run: |
          echo "Source Check started"
          test -f .github/workflows/source-check.yml
          echo "Workflow file OK"
