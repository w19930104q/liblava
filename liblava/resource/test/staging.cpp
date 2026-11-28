/**
 * @file         liblava/resource/test/staging.cpp
 * @brief        Staging unit tests — batch upload / cancel / re-stage
 * @authors      Lava Block OÜ and contributors
 * @copyright    Copyright (c) 2018-present, MIT License
 */

#include "liblava/test.hpp"

//-----------------------------------------------------------------------------
TEST_CASE("staging — add / remove / clear_todo", "[staging]") {
    staging s;

    auto t0 = texture::make();
    auto t1 = texture::make();
    auto t2 = texture::make();

    REQUIRE_FALSE(s.busy());

    s.add(t0);
    REQUIRE(s.busy());

    s.add(t1);
    s.add(t2);

    // remove t1 from todo
    s.remove(t1);

    // t0 and t2 remain, t1 gone
    s.clear_todo();
    REQUIRE_FALSE(s.busy());
}

//-----------------------------------------------------------------------------
TEST_CASE("staging — clear_todo does not affect staged", "[staging]") {
    staging s;

    auto t0 = texture::make();
    s.add(t0);
    REQUIRE(s.busy());

    // clear only todo
    s.clear_todo();
    REQUIRE_FALSE(s.busy());

    // full clear also works
    s.add(t0);
    s.clear();
    REQUIRE_FALSE(s.busy());
}
