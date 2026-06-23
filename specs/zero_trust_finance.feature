Feature: Zero-Trust Multi-Agent Personal Finance Pipeline

  Scenario: Processing messy financial inputs safely
    Given a raw expense log string containing sensitive data tokens
    When Agent 1 (Privacy Gate) evaluates the initial input block
    Then all local location indicators and payment variables are stripped out
    When Agent 2 (Data Parser) formats the sanitized stream
    Then the final structured ledger is compiled as flat YAML data